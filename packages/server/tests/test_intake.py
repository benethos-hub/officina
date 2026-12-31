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
from sqlalchemy.exc import IntegrityError, OperationalError

from benethos_officina_common.messaging.events import (
    AgentFailed,
    Event,
    event_to_bytes,
)
from benethos_officina_common.messaging.subjects import events_of_agent
from benethos_officina_server.domain.runs.reading import RunState, StoredRuns
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.intake.events import GiveUp, Intake, TakeEvent
from benethos_officina_worker.connection.opening import WorkerConnection


async def _never(event: Event, error: str) -> None:
    raise AssertionError("no event is given up here")


class Setting:
    """An intake of the test and the events that were taken."""

    def __init__(self, client: Client, stream: str, prefix: str) -> None:
        self.taken: list[Event] = []
        self._client = client
        self._stream = stream
        self._prefix = prefix
        self._changed = asyncio.Event()

    @asynccontextmanager
    async def running(
        self, take: TakeEvent, give_up: GiveUp | None = None
    ) -> AsyncIterator[None]:
        async def take_and_note(event: Event) -> None:
            await take(event)
            self.taken.append(event)
            self._changed.set()

        intake = Intake(
            self._client,
            self._prefix,
            take_and_note,
            give_up or _never,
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


@pytest.mark.parametrize(
    "error", [RuntimeError("private"), IntegrityError("private", None, Exception())]
)
async def test_an_event_that_fails_each_time_is_dropped_and_its_agent_fails(
    error: Exception,
    setting: Setting,
    worker: WorkerConnection,
    subject_prefix: str,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_id, other_id = await working(), await working()
    bad, later = make_event(run_id, 1), make_event(run_id, 2)
    attempts = 0

    async def take(event: Event) -> None:
        nonlocal attempts
        if event.id == bad.id:
            attempts += 1
            raise error
        await events.take(event)

    await worker.report(bad)
    await worker.report(later)
    await worker.report(make_event(other_id, 1))
    async with setting.running(take, events.give_up):
        await setting.wait_for(1)
    assert attempts == 10
    assert await _seqs(stored_runs, other_id) == [1]
    assert (await stored_runs.run(run_id)).state == RunState.FAILED
    (last,) = await stored_runs.events(run_id, after=0, limit=10)
    assert isinstance(last.event, AgentFailed)
    assert last.event.data.error == "EventNotStored"
    assert type(error).__name__ in last.event.data.message.text
    first = caplog.records[0].getMessage()
    assert str(bad.id) in first
    assert events_of_agent(run_id, bad.agent_id, subject_prefix) in first
    assert "in benethos_officina_" in first
    assert "private" not in caplog.text


async def test_a_database_that_is_away_drops_no_event(
    setting: Setting,
    worker: WorkerConnection,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    # The last one is no fault of the database, and the first of its kind.
    errors: list[Exception] = [
        *(OperationalError("", None, Exception()) for _ in range(12)),
        RuntimeError(),
    ]

    async def take(event: Event) -> None:
        if errors:
            raise errors.pop(0)
        await events.take(event)

    await worker.report(make_event(run_id, 1))
    async with setting.running(take):
        await setting.wait_for(1)
    assert await _seqs(stored_runs, run_id) == [1]


async def test_an_agent_that_cannot_fail_holds_up_no_event_either(
    setting: Setting,
    worker: WorkerConnection,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    given_up = []

    async def take(event: Event) -> None:
        if event.seq == 1:
            raise RuntimeError
        await events.take(event)

    async def give_up(event: Event, error: str) -> None:
        given_up.append((event.seq, error))
        if len(given_up) == 1:
            raise OperationalError("", None, Exception())
        raise KeyError

    await worker.report(make_event(run_id, 1))
    await worker.report(make_event(run_id, 2))
    async with setting.running(take, give_up):
        await setting.wait_for(1)
    # While the database is away the event stays.
    assert given_up == [(1, "RuntimeError")] * 2
    assert await _seqs(stored_runs, run_id) == [2]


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
