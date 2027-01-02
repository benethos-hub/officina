"""A WebSocket gets every event exactly once and in order."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from benethos_officina_common.messaging.events import Event
from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.messaging.tree import Answer
from benethos_officina_common.messaging.turns import BeginTurn, Task
from benethos_officina_common.texts import MAX_NUMBER
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Change, Changes, Live
from benethos_officina_server.domain.runs.reading import Run, StoredEvent, StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.pauses import Pauses
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from given_runs import open_as_coordinator

Working = Callable[..., Awaitable[UUID]]


class System:
    """A server of the test and the way an event takes into it."""

    def __init__(
        self,
        reader: StoredRuns,
        live: Live,
        events: Events,
        address: str,
        headers: dict[str, str],
    ) -> None:
        self.live = live
        self.address = address
        self._reader = reader
        self._events = events
        self._headers = headers

    async def add(self, event: Event) -> int:
        """Store an event and return its position."""
        await self._events.take(event)
        stored = await self._reader.events(event.run_id, after=0, limit=1000)
        return stored[-1].position

    def watch(self, run_id: UUID, after: int = 0) -> connect:
        return self.connect(f"/api/live/runs/{run_id}?after={after}")

    def connect(self, path: str, origin: Any = None) -> connect:
        """Open a live connection as the page of the user does."""
        return connect(
            self.address + path, origin=origin, additional_headers=self._headers
        )


@pytest.fixture
def system(
    stored_runs: StoredRuns, live: Live, events: Events, address: str, signed_in: Any
) -> System:
    # A live connection names its origin in a way of its own.
    headers = {"Cookie": signed_in.headers["Cookie"]}
    return System(stored_runs, live, events, address, headers)


async def _receive(connection: ClientConnection, count: int) -> list[Any]:
    """Return the next messages, but for those about an agent."""
    messages: list[Any] = []
    # One test stores 150 events, one after another, while it waits here. That takes
    # over three seconds alone, and longer when other tests run at the same time.
    async with asyncio.timeout(60):
        while len(messages) < count:
            message = json.loads(await connection.recv())
            if message.get("kind") != "agent_changed":
                messages.append(message)
    return messages


async def _is_silent(connection: ClientConnection) -> bool:
    try:
        async with asyncio.timeout(0.1):
            while json.loads(await connection.recv()).get("kind") == "agent_changed":
                pass
    except TimeoutError:
        return True
    return False


async def test_a_watcher_gets_what_is_stored_and_then_what_is_new(
    system: System, working: Working, make_event: Callable[..., Event]
) -> None:
    run_id = await working()
    positions = [await system.add(make_event(run_id, seq)) for seq in (1, 2, 3)]
    async with system.watch(run_id, after=positions[0]) as connection:
        first = await _receive(connection, 2)
        positions += [await system.add(make_event(run_id, seq)) for seq in (4, 5)]
        then = await _receive(connection, 2)
        assert await _is_silent(connection)
    assert [event["position"] for event in first + then] == positions[1:]
    assert [event["seq"] for event in first + then] == [2, 3, 4, 5]


async def test_nothing_is_lost_or_doubled_while_events_arrive(
    system: System, working: Working, make_event: Callable[..., Event]
) -> None:
    run_id = await working()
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
    working: Working,
    stored_runs: StoredRuns,
    database: Database,
    tasks: Tasks,
    catalog: Catalog,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    late = make_event(run_id, 2)

    class SlowReader(StoredRuns):
        """Stores an event right after a page was read without it."""

        def __init__(self) -> None:
            super().__init__(database)
            self.added = False

        async def events(
            self, run_id: UUID, after: int, limit: int
        ) -> list[StoredEvent]:
            page = await super().events(run_id, after, limit)
            if not self.added:
                self.added = True
                await events.take(late)
            return page

    live = Live(SlowReader())
    events = Events(database, live, tasks, catalog, SummarySizes())
    await events.take(make_event(run_id, 1))
    given = live.follow(run_id, after=0)
    async with asyncio.timeout(5):
        news = [await anext(given) for _ in range(3)]
    await given.aclose()
    seqs = [one.event.seq for one in news if isinstance(one, StoredEvent)]
    assert seqs == [1, 2]


async def test_a_listener_that_fails_does_not_undo_the_event(
    working: Working,
    stored_runs: StoredRuns,
    database: Database,
    tasks: Tasks,
    catalog: Catalog,
    make_event: Callable[..., Event],
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_id = await working()

    class BrokenReader(StoredRuns):
        async def run_of_anybody(self, run_id: UUID) -> Run:
            raise RuntimeError("private words")

    live = Live(BrokenReader(database))
    with live.changes(by=uuid4()):
        await Events(database, live, tasks, catalog, SummarySizes()).take(
            make_event(run_id, 1, "agent_failed")
        )
    assert len(await stored_runs.events(run_id, after=0, limit=10)) == 1
    assert "RuntimeError" in caplog.text
    assert "private" not in caplog.text


async def test_a_closed_connection_does_not_disturb_the_others(
    system: System, working: Working, make_event: Callable[..., Event]
) -> None:
    run_id = await working()
    async with system.watch(run_id) as stays:
        async with system.watch(run_id) as goes:
            await system.add(make_event(run_id, 1))
            await _receive(goes, 1)
        await system.add(make_event(run_id, 2))
        events = await _receive(stays, 2)
    assert [event["seq"] for event in events] == [1, 2]


async def test_the_list_learns_about_new_runs_and_states(
    system: System,
    working: Working,
    projects: Projects,
    make_event: Callable[..., Event],
) -> None:
    async with system.connect("/api/live/changes") as connection:
        run_id = await working()
        # The run began in a new thread of a new project.
        project, thread, change = await _receive(connection, 3)
        assert (project["what"], thread["what"]) == ("project", "thread")
        assert change == {
            "what": "run",
            "run_id": str(run_id),
            "thread_id": thread["thread_id"],
            "project_id": project["project_id"],
        }
        # The run was opened and began. Both can be one change. The change of another
        # project comes behind them, however long they take.
        await projects.enter("another", makes_repository=True)
        while (await _receive(connection, 1))[0]["what"] != "project":
            pass
        await system.add(make_event(run_id, 1, "agent_started"))
        await system.add(make_event(run_id, 2))
        assert await _is_silent(connection)
        await system.add(make_event(run_id, 3, "agent_failed"))
        assert await _receive(connection, 1) == [change]
        assert await _is_silent(connection)


async def _next(changes: Changes) -> Change:
    change = await changes.next()
    assert isinstance(change, Change)
    return change


async def _told(changes: Changes) -> list[Change]:
    """Take the changes that are there, but for those about an agent."""
    told = []
    try:
        while True:
            async with asyncio.timeout(0.2):
                change = await changes.next()
            if isinstance(change, Change):
                told.append(change)
    except TimeoutError:
        return told


async def test_a_slow_listener_gets_a_change_once(
    begin_run: Callable[..., Awaitable[UUID]], live: Live
) -> None:
    first, second = await begin_run("first"), await begin_run("second")
    with live.changes() as changes:
        for run_id in (first, second, first):
            await live.tell(run_id, run_changed=True)
        assert [(await _next(changes)).run_id for _ in range(2)] == [first, second]
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.05):
                await changes.next()


async def test_the_list_learns_about_a_run_that_a_notice_begins(
    database: Database, threads: Threads, work: Any, console: UUID, live: Live
) -> None:
    project_id = (await threads.one(console)).project_id
    thread_id = await open_as_coordinator(database, project_id, "Count")
    family = await work(await threads.enter(thread_id, "a task"))
    with live.changes() as changes:
        await family.finish(family.root)
        told = await _told(changes)
    (begun,) = await threads.runs(console)
    assert told == [
        Change("run", run_id=run_id, thread_id=line, project_id=project_id)
        for run_id, line in ((family.run_id, thread_id), (begun.id, console))
    ]


async def test_projects_and_threads_are_told_with_their_ids(
    projects: Projects, threads: Threads, runs: Runs, live: Live
) -> None:
    with live.changes() as changes:
        project = await projects.enter("parking")
        thread = await threads.open(project.id, "Count", None)
        run_id = await threads.enter(thread.id, "a task")
        assert await _next(changes) == Change("project", project_id=project.id)
        of_thread = Change("thread", thread_id=thread.id, project_id=project.id)
        assert await _next(changes) == of_thread
        assert await _next(changes) == Change("run", run_id, thread.id, project.id)
        await projects.change(project.id, description="Lots.")
        assert (await _next(changes)).what == "project"
        await runs.stop(run_id)
        assert (await _next(changes)).run_id == run_id
        for change in (threads.go_on, threads.close):
            await change(thread.id)
            assert await _next(changes) == of_thread


async def test_only_another_list_of_what_waits_is_a_change(
    live: Live, family: Any, messages: Messages, pauses: Pauses
) -> None:
    async def next_one() -> str:
        """Return the next change that is not about the notice to the console."""
        async with asyncio.timeout(10):
            while (change := await _next(changes)).what == "run":
                assert change.run_id != family.run_id
        return change.what

    async def nothing_comes() -> bool:
        try:
            async with asyncio.timeout(0.2):
                await next_one()
        except TimeoutError:
            return True
        return False

    with live.changes() as changes:
        await changes.begin()
        await family.ask(family.root)
        # The question waits once the turn has ended.
        assert await nothing_comes()
        await family.wait("ask")
        assert await next_one() == "waiting"
        await messages.send_as_person(Answer(to=family.root, text="So."))
        assert await next_one() == "waiting"
        assert await nothing_comes()
        # A pause counts when a person has to end it.
        await family.begin(family.root)
        await family.pause()
        assert await nothing_comes()
        await pauses.go_on(family.root)
        await family.begin(family.root)
        await family.pause(reason="money")
        assert await next_one() == "waiting"
        await pauses.go_on(family.root)
        assert await next_one() == "waiting"


async def test_an_agent_keeps_what_its_newest_request_sent(family: Any) -> None:
    (root,) = await family.agents()
    assert (root.context_tokens, root.context_window) == (None, None)
    await family.answered()
    # The next request runs already.
    await family.requested()
    (root,) = await family.agents()
    assert (root.context_tokens, root.context_window) == (7, 100)


@pytest.mark.usefixtures("sign_clock")
async def test_the_lists_hear_how_far_an_answer_is(
    system: System, working: Working
) -> None:
    run_id, agent_id = await working(), uuid4()
    sign = RequestSign(
        run_id=run_id, agent_id=agent_id, turn=1, phase="thinks", seconds=2, tokens=9
    )
    system.live.show(sign)
    async with system.connect("/api/live/changes") as connection:
        message = {
            "kind": "request_at_work",
            "run_id": str(run_id),
            "agent_id": str(agent_id),
            "phase": "thinks",
            "seconds": 2,
            "tokens": 9,
        }
        # One that came before the page was opened, and then a new one.
        assert await _receive(connection, 1) == [message]
        system.live.show(sign.model_copy(update={"phase": None}))
        assert await _receive(connection, 1) == [message | {"phase": None}]


async def test_a_watcher_gets_the_agent_each_time_it_changes(
    system: System,
    start: Callable[..., Awaitable[Task]],
    turns: Turns,
    make_event: Callable[..., Event],
) -> None:
    async def state() -> str:
        async with asyncio.timeout(5):
            while True:
                message = json.loads(await connection.recv())
                if message["kind"] == "agent_changed":
                    assert message["agent"]["id"] == str(task.agent_id)
                    return str(message["agent"]["state"])

    task = await start()
    async with system.watch(task.run_id) as connection:
        assert await state() == "ready"
        await turns.begin(BeginTurn(id=uuid4(), task=task))
        assert await state() == "working"
        await system.add(make_event(task.run_id, 1))
        await system.add(make_event(task.run_id, 2, "agent_finished"))
        assert await state() == "finished"


async def test_a_watcher_after_the_largest_position_gets_the_agents_alone(
    system: System,
    start: Callable[..., Awaitable[Task]],
    turns: Turns,
    make_event: Callable[..., Event],
) -> None:
    """A page that shows nothing of the events of a run joins so."""

    async def until(state: str) -> None:
        async with asyncio.timeout(5):
            while True:
                message = json.loads(await connection.recv())
                # An event has a kind of its own, so one would fail the test.
                assert message["kind"] == "agent_changed"
                if message["agent"]["state"] == state:
                    return

    task = await start()
    async with system.watch(task.run_id, after=MAX_NUMBER) as connection:
        await until("ready")
        await turns.begin(BeginTurn(id=uuid4(), task=task))
        await until("working")
        await system.add(make_event(task.run_id, 1))
        await system.add(make_event(task.run_id, 2, "agent_finished"))
        await until("finished")
        assert await _is_silent(connection)


async def test_an_unknown_run_closes_the_connection(system: System) -> None:
    async with system.watch(uuid4()) as connection:
        with pytest.raises(ConnectionClosed) as closed:
            await _receive(connection, 1)
    assert closed.value.rcvd is not None
    assert closed.value.rcvd.code == 4404


async def test_the_page_of_another_site_is_refused(
    system: System, working: Working
) -> None:
    run_id = await working()
    own = system.address.replace("ws:", "http:")
    for path in ("/api/live/changes", f"/api/live/runs/{run_id}"):
        async with system.connect(path, own):
            pass
        with pytest.raises(InvalidStatus) as refused:
            async with system.connect(path, "https://other.example"):
                pass
        assert refused.value.response.status_code == 403
