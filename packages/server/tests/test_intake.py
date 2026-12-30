"""Events go from the stream into the database, once and in order."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import nats
import pytest
from nats.aio.client import Client

from benethos_officina_common.messaging.events import Event, event_to_bytes
from benethos_officina_common.messaging.subjects import events_of_agent
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.intake.events import Intake, TakeEvent
from benethos_officina_worker.connection.opening import WorkerConnection


class Setting:
    """An intake of the test and the events that were taken."""

    def __init__(self, client: Client, stream: str, prefix: str) -> None:
        self.taken: list[Event] = []
        self._client = client
        self._stream = stream
        self._prefix = prefix
        self._changed = asyncio.Event()

    @asynccontextmanager
    async def running(self, take: TakeEvent) -> AsyncIterator[None]:
        async def take_and_note(event: Event) -> None:
            await take(event)
            self.taken.append(event)
            self._changed.set()

        intake = Intake(
            self._client,
            self._prefix,
            take_and_note,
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
            while len(self.taken) < count:
                self._changed.clear()
                await self._changed.wait()


@pytest.fixture
def setting(nats_client: Client, stream: str, subject_prefix: str) -> Setting:
    return Setting(nats_client, stream, subject_prefix)


async def _seqs(stored_runs: StoredRuns, run_id: UUID) -> list[int]:
    stored = await stored_runs.events(run_id, after=0, limit=100)
    return [one.event.seq for one in stored]


async def test_reported_events_arrive_in_order(
    setting: Setting,
    worker: WorkerConnection,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    async with setting.running(events.take):
        for seq in range(1, 6):
            await worker.report(make_event(run_id, seq))
        await setting.wait_for(5)
    assert await _seqs(stored_runs, run_id) == [1, 2, 3, 4, 5]


async def test_events_wait_for_an_intake_that_is_not_running(
    setting: Setting,
    worker: WorkerConnection,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    async with setting.running(events.take):
        await worker.report(make_event(run_id, 1))
        await setting.wait_for(1)
    await worker.report(make_event(run_id, 2))
    async with setting.running(events.take):
        await setting.wait_for(2)
    assert await _seqs(stored_runs, run_id) == [1, 2]


async def test_an_event_that_cannot_be_kept_is_dropped(
    setting: Setting,
    worker: WorkerConnection,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_id = await working()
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
        async with setting.running(events.take):
            await setting.wait_for(2)
    assert await _seqs(stored_runs, run_id) == [1, 2]
    assert len(caplog.records) == 5
    assert str(unknown.id) in caplog.text
    assert "private" not in caplog.text


async def test_an_event_comes_again_after_a_failure_of_the_storage(
    setting: Setting,
    worker: WorkerConnection,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    attempts: list[int] = []

    async def fail_once(event: Event) -> None:
        attempts.append(event.seq)
        if len(attempts) == 1:
            raise RuntimeError
        await events.take(event)

    await worker.report(make_event(run_id, 1))
    await worker.report(make_event(run_id, 2))
    async with setting.running(fail_once):
        await setting.wait_for(2)
    # The later event waited, so the order holds.
    assert attempts == [1, 1, 2]
    assert await _seqs(stored_runs, run_id) == [1, 2]


async def test_a_known_event_is_confirmed_and_stored_once(
    setting: Setting,
    worker: WorkerConnection,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    known = make_event(run_id, 1)
    await events.take(known)
    await worker.report(known)
    await worker.report(make_event(run_id, 2))
    async with setting.running(events.take):
        await setting.wait_for(2)
    assert await _seqs(stored_runs, run_id) == [1, 2]


@pytest.mark.parametrize(
    "header",
    [("Status", "408"), ("Status", "404"), ("Status", "100"), ("Status", "abc")]
    + [("Description", "text"), ("nats-msg-id", "text")],
    ids=":".join,
)
async def test_an_event_with_another_header_is_dropped(
    header: tuple[str, str],
    setting: Setting,
    worker: WorkerConnection,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    event = make_event(run_id, 1)
    user, password = nats_worker
    bare = await nats.connect(nats_address, user=user, password=password)
    try:
        await bare.jetstream().publish(
            events_of_agent(run_id, event.agent_id, subject_prefix),
            event_to_bytes(event),
            headers=dict([header]),
        )
    finally:
        await bare.close()
    await worker.report(make_event(run_id, 2))
    async with setting.running(events.take):
        await setting.wait_for(1)
    assert await _seqs(stored_runs, run_id) == [2]
