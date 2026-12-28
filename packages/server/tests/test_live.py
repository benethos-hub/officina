"""A WebSocket gets every event exactly once and in order."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
import uvicorn
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from agent_xt_common.events import Event
from agent_xt_server.api.app import create_app
from agent_xt_server.live import Live
from agent_xt_server.runs import Run, StoredEvent
from agent_xt_server.storage.database import Database


class System:
    """A server of the test and the way an event takes into it."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.live = Live(database)
        self.address = ""

    async def add(self, event: Event) -> int:
        position = await self.database.add_event(event)
        assert position is not None
        await self.live.event_stored(StoredEvent(position, event))
        return position

    def watch(self, run_id: UUID, after: int = 0) -> connect:
        return connect(f"{self.address}/api/live/runs/{run_id}?after={after}")


@pytest.fixture
async def system(database: Database) -> AsyncIterator[System]:
    system = System(database)
    app = create_app(database, system.live)
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None)
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(5):
        while not server.started:
            await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    system.address = f"ws://127.0.0.1:{port}"
    yield system
    server.should_exit = True
    await serving


async def _receive(connection: ClientConnection, count: int) -> list[Any]:
    async with asyncio.timeout(5):
        return [json.loads(await connection.recv()) for _ in range(count)]


async def _is_silent(connection: ClientConnection) -> bool:
    try:
        async with asyncio.timeout(0.1):
            await connection.recv()
    except TimeoutError:
        return True
    return False


async def test_a_watcher_gets_what_is_stored_and_then_what_is_new(
    system: System, make_event: Callable[..., Event]
) -> None:
    run_id = await system.database.open_run("a task")
    positions = [await system.add(make_event(run_id, seq)) for seq in (1, 2, 3)]
    async with system.watch(run_id, after=positions[0]) as connection:
        first = await _receive(connection, 2)
        positions += [await system.add(make_event(run_id, seq)) for seq in (4, 5)]
        then = await _receive(connection, 2)
        assert await _is_silent(connection)
    assert [event["position"] for event in first + then] == positions[1:]
    assert [event["seq"] for event in first + then] == [2, 3, 4, 5]


async def test_nothing_is_lost_or_doubled_while_events_arrive(
    system: System, make_event: Callable[..., Event]
) -> None:
    run_id = await system.database.open_run("a task")
    # More than one page is stored before anyone watches.
    for seq in range(1, 151):
        await system.add(make_event(run_id, seq))

    async def report() -> None:
        for seq in range(151, 301):
            await system.add(make_event(run_id, seq))

    async with system.watch(run_id) as one, asyncio.TaskGroup() as tasks:
        tasks.create_task(report())
        async with system.watch(run_id) as two:
            received = await asyncio.gather(_receive(one, 300), _receive(two, 300))
            assert await _is_silent(one)
            assert await _is_silent(two)
    for events in received:
        assert [event["seq"] for event in events] == list(range(1, 301))


async def test_an_event_that_arrives_while_the_stored_ones_are_read_is_sent(
    database: Database, make_event: Callable[..., Event]
) -> None:
    run_id = await database.open_run("a task")
    late = make_event(run_id, 2)

    class SlowReader:
        """Stores an event right after a page was read without it."""

        def __init__(self) -> None:
            self.added = False

        async def runs(self) -> list[Run]:
            return await database.runs()

        async def run(self, run_id: UUID) -> Run:
            return await database.run(run_id)

        async def events(
            self, run_id: UUID, after: int, limit: int
        ) -> list[StoredEvent]:
            page = await database.events(run_id, after, limit)
            if not self.added:
                self.added = True
                position = await database.add_event(late)
                assert position is not None
                await live.event_stored(StoredEvent(position, late))
            return page

    live = Live(SlowReader())
    await database.add_event(make_event(run_id, 1))
    events = live.events(run_id, after=0)
    async with asyncio.timeout(5):
        seqs = [(await anext(events)).event.seq for _ in range(2)]
    await events.aclose()
    assert seqs == [1, 2]


async def test_a_closed_connection_does_not_disturb_the_others(
    system: System, make_event: Callable[..., Event]
) -> None:
    run_id = await system.database.open_run("a task")
    async with system.watch(run_id) as stays:
        async with system.watch(run_id) as goes:
            await system.add(make_event(run_id, 1))
            await _receive(goes, 1)
        await system.add(make_event(run_id, 2))
        events = await _receive(stays, 2)
    assert [event["seq"] for event in events] == [1, 2]


async def test_the_list_learns_about_new_runs_and_states(
    system: System, make_event: Callable[..., Event]
) -> None:
    async with connect(f"{system.address}/api/live/runs") as connection:
        run_id = await system.database.open_run("a task")
        await system.live.run_changed(run_id)
        (opened,) = await _receive(connection, 1)
        await system.add(make_event(run_id, 1, "agent_started"))
        await system.add(make_event(run_id, 2))
        (running,) = await _receive(connection, 1)
        await system.add(make_event(run_id, 3, "agent_failed"))
        (failed,) = await _receive(connection, 1)
        assert await _is_silent(connection)
    assert opened["task"] == "a task"
    assert {run["id"] for run in (opened, running, failed)} == {str(run_id)}
    states = [run["state"] for run in (opened, running, failed)]
    assert states == ["opened", "running", "failed"]


async def test_a_slow_listener_gets_the_newest_state(database: Database) -> None:
    live = Live(database)
    with live.changed_runs() as changed:
        first = await database.open_run("first")
        second = await database.open_run("second")
        for run_id in (first, second, first):
            await live.run_changed(run_id)
        assert [(await changed.next()).id for _ in range(2)] == [first, second]


async def test_an_unknown_run_closes_the_connection(system: System) -> None:
    async with system.watch(uuid4()) as connection:
        with pytest.raises(ConnectionClosed) as closed:
            await _receive(connection, 1)
    assert closed.value.rcvd is not None
    assert closed.value.rcvd.code == 4404


async def test_the_page_of_another_site_is_refused(system: System) -> None:
    run_id = await system.database.open_run("a task")
    own = system.address.replace("ws:", "http:")
    for path in ("/api/live/runs", f"/api/live/runs/{run_id}"):
        async with connect(system.address + path, origin=own):
            pass
        with pytest.raises(InvalidStatus) as refused:
            async with connect(system.address + path, origin="https://other.example"):
                pass
        assert refused.value.response.status_code == 403
