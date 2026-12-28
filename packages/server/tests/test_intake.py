"""Events go from the stream into the database, once and in order."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import nats
import pytest
from nats.aio.client import Client

from agent_xt_client.connection import WorkerConnection
from agent_xt_common.events import Event, event_to_bytes
from agent_xt_common.subjects import events_of_agent
from agent_xt_server.messaging.intake import AddEvent, Intake
from agent_xt_server.runs import StoredEvent
from agent_xt_server.storage.database import Database


class Setting:
    """An intake of the test and what it passed on."""

    def __init__(self, client: Client, stream: str, prefix: str) -> None:
        self.passed_on: list[StoredEvent] = []
        self._client = client
        self._stream = stream
        self._prefix = prefix
        self._changed = asyncio.Event()

    async def _keep(self, stored: StoredEvent) -> None:
        self.passed_on.append(stored)
        self._changed.set()

    @asynccontextmanager
    async def running(self, add_event: AddEvent) -> AsyncIterator[None]:
        intake = Intake(
            self._client,
            self._prefix,
            add_event,
            self._keep,
            retry_after=0.05,
            request_wait=0.1,
        )
        stop = asyncio.Event()
        async with asyncio.timeout(10), asyncio.TaskGroup() as tasks:
            tasks.create_task(intake.run(self._stream, stop))
            try:
                yield
            finally:
                stop.set()

    async def wait_for(self, count: int) -> None:
        async with asyncio.timeout(5):
            while len(self.passed_on) < count:
                self._changed.clear()
                await self._changed.wait()


@pytest.fixture
def setting(nats_client: Client, stream: str, subject_prefix: str) -> Setting:
    return Setting(nats_client, stream, subject_prefix)


async def _seqs(database: Database, run_id: UUID) -> list[int]:
    stored = await database.events(run_id, after=0, limit=100)
    return [one.event.seq for one in stored]


async def test_reported_events_arrive_in_order(
    setting: Setting,
    worker: WorkerConnection,
    database: Database,
    make_event: Callable[..., Event],
) -> None:
    run_id = await database.open_run("a task")
    async with setting.running(database.add_event):
        for seq in range(1, 6):
            await worker.report(make_event(run_id, seq))
        await setting.wait_for(5)
    assert await _seqs(database, run_id) == [1, 2, 3, 4, 5]
    assert setting.passed_on == await database.events(run_id, after=0, limit=100)


async def test_events_wait_for_an_intake_that_is_not_running(
    setting: Setting,
    worker: WorkerConnection,
    database: Database,
    make_event: Callable[..., Event],
) -> None:
    run_id = await database.open_run("a task")
    async with setting.running(database.add_event):
        await worker.report(make_event(run_id, 1))
        await setting.wait_for(1)
    await worker.report(make_event(run_id, 2))
    async with setting.running(database.add_event):
        await setting.wait_for(2)
    assert await _seqs(database, run_id) == [1, 2]


async def test_an_event_that_cannot_be_kept_is_dropped(
    setting: Setting,
    worker: WorkerConnection,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
    database: Database,
    make_event: Callable[..., Event],
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_id = await database.open_run("a task")
    event = make_event(run_id, 1)
    user, password = nats_worker
    bare = await nats.connect(nats_address, user=user, password=password)
    try:
        jetstream = bare.jetstream()
        own = events_of_agent(run_id, event.agent_id, subject_prefix)
        await jetstream.publish(own, b"private words")
        # An event under the subject of another run.
        other = events_of_agent(uuid4(), event.agent_id, subject_prefix)
        await jetstream.publish(other, event_to_bytes(event))
        await jetstream.publish(f"{subject_prefix}.events.a", event_to_bytes(event))
    finally:
        await bare.close()
    unknown = make_event(uuid4(), 1)
    await worker.report(unknown)
    await worker.report(event)
    await worker.report(make_event(run_id, 1))  # The number is taken.
    await worker.report(make_event(run_id, 2))

    with caplog.at_level(logging.WARNING):
        async with setting.running(database.add_event):
            await setting.wait_for(2)
    assert await _seqs(database, run_id) == [1, 2]
    assert len(caplog.records) == 5
    assert str(unknown.id) in caplog.text
    assert "private" not in caplog.text


async def test_an_event_comes_again_after_a_failure_of_the_storage(
    setting: Setting,
    worker: WorkerConnection,
    database: Database,
    make_event: Callable[..., Event],
) -> None:
    run_id = await database.open_run("a task")
    attempts: list[int] = []

    async def fail_once(event: Event) -> int | None:
        attempts.append(event.seq)
        if len(attempts) == 1:
            raise RuntimeError
        return await database.add_event(event)

    await worker.report(make_event(run_id, 1))
    await worker.report(make_event(run_id, 2))
    async with setting.running(fail_once):
        await setting.wait_for(2)
    # The later event waited, so the order holds.
    assert attempts == [1, 1, 2]
    assert await _seqs(database, run_id) == [1, 2]


async def test_a_known_event_is_confirmed_and_not_passed_on(
    setting: Setting,
    worker: WorkerConnection,
    database: Database,
    make_event: Callable[..., Event],
) -> None:
    run_id = await database.open_run("a task")
    known = make_event(run_id, 1)
    await database.add_event(known)
    await worker.report(known)
    await worker.report(make_event(run_id, 2))
    async with setting.running(database.add_event):
        await setting.wait_for(1)
    assert [stored.event.seq for stored in setting.passed_on] == [2]
    assert await _seqs(database, run_id) == [1, 2]


async def test_a_listener_that_fails_does_not_stop_the_intake(
    nats_client: Client,
    stream: str,
    subject_prefix: str,
    worker: WorkerConnection,
    database: Database,
    make_event: Callable[..., Event],
) -> None:
    run_id = await database.open_run("a task")
    stop = asyncio.Event()

    async def fail(stored: StoredEvent) -> None:
        if stored.event.seq == 2:
            stop.set()
        raise RuntimeError

    await worker.report(make_event(run_id, 1))
    await worker.report(make_event(run_id, 2))
    async with asyncio.timeout(5):
        intake = Intake(
            nats_client, subject_prefix, database.add_event, fail, request_wait=0.1
        )
        await intake.run(stream, stop)
    assert await _seqs(database, run_id) == [1, 2]


@pytest.mark.parametrize("status", ["408", "404", "100", "abc"])
async def test_a_header_of_a_worker_does_not_stop_the_intake(
    status: str,
    setting: Setting,
    worker: WorkerConnection,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
    database: Database,
    make_event: Callable[..., Event],
) -> None:
    run_id = await database.open_run("a task")
    event = make_event(run_id, 1)
    user, password = nats_worker
    bare = await nats.connect(nats_address, user=user, password=password)
    try:
        await bare.jetstream().publish(
            events_of_agent(run_id, event.agent_id, subject_prefix),
            event_to_bytes(event),
            headers={"Status": status},
        )
    finally:
        await bare.close()
    await worker.report(make_event(run_id, 2))
    async with setting.running(database.add_event):
        await _until_stored(database, run_id, 2)


async def _until_stored(database: Database, run_id: UUID, seq: int) -> None:
    async with asyncio.timeout(5):
        while seq not in await _seqs(database, run_id):
            await asyncio.sleep(0.02)
