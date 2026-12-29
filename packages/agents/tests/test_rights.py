"""What the user ``worker`` may do in NATS, and what NATS refuses it.

These tests hold the configuration of the server in
``containers/test-nats-server``, not the code of this package.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import nats
import pytest
from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.errors import TimeoutError as NatsTimeoutError
from nats.js.api import ConsumerConfig, RetentionPolicy
from nats.js.errors import NotFoundError

from agent_xt_agents.connection import WorkerConnection
from agent_xt_common.events import Event, event_to_bytes
from agent_xt_common.subjects import (
    TASK_CONSUMER,
    all_events,
    all_tasks,
    begin_turn,
    events_of_agent,
    tasks_of_pool,
    tasks_stream,
)


@dataclass
class BareWorker:
    """A bare connection as ``worker`` and what NATS refused on it."""

    client: Client
    refusals: asyncio.Queue[str] = field(default_factory=asyncio.Queue)

    async def refusal(self) -> str:
        """Wait for the next refusal. NATS may send it after a flush."""
        async with asyncio.timeout(2):
            return (await self.refusals.get()).lower()


@pytest.fixture
async def bare(
    nats_address: str, nats_worker: tuple[str, str]
) -> AsyncIterator[BareWorker]:
    refusals: asyncio.Queue[str] = asyncio.Queue()

    async def note(error: Exception) -> None:
        refusals.put_nowait(str(error))

    user, password = nats_worker
    client = await nats.connect(
        nats_address, user=user, password=password, error_cb=note
    )
    yield BareWorker(client, refusals)
    await client.close()


@pytest.fixture
async def tasks(server: Client, subject_prefix: str) -> AsyncIterator[str]:
    """The name of a stream of tasks with the consumer of the workers."""
    name = tasks_stream(subject_prefix)
    jetstream = server.jetstream()
    await jetstream.add_stream(
        name=name,
        subjects=[all_tasks(subject_prefix)],
        retention=RetentionPolicy.WORK_QUEUE,
    )
    await jetstream.add_consumer(name, ConsumerConfig(durable_name=TASK_CONSUMER))
    yield name
    await jetstream.delete_stream(name)


async def test_a_worker_reports_an_event_and_asks_the_server(
    worker: WorkerConnection,
    bare: BareWorker,
    server: Client,
    stream: str,
    event: Event,
    subject_prefix: str,
) -> None:
    async def answer(message: Msg) -> None:
        await message.respond(b"an answer")

    await server.subscribe(begin_turn(subject_prefix), cb=answer)
    await server.flush()
    await worker.report(event)
    message = await bare.client.request(begin_turn(subject_prefix), b"", timeout=2)
    assert message.data == b"an answer"


async def test_a_worker_cannot_create_a_stream(
    bare: BareWorker, server: Client, subject_prefix: str
) -> None:
    name = f"WORKER_{subject_prefix}"
    with pytest.raises(NatsTimeoutError):
        await bare.client.jetstream(timeout=0.3).add_stream(
            name=name, subjects=[all_events(subject_prefix)]
        )
    assert "permissions violation for publish" in await bare.refusal()
    with pytest.raises(NotFoundError):
        await server.jetstream().stream_info(name)


async def test_a_worker_cannot_create_a_consumer(
    bare: BareWorker, server: Client, stream: str
) -> None:
    with pytest.raises(NatsTimeoutError):
        await bare.client.jetstream(timeout=0.3).add_consumer(
            stream, ConsumerConfig(durable_name="worker")
        )
    assert "permissions violation for publish" in await bare.refusal()
    assert await server.jetstream().consumers_info(stream) == []


async def test_a_worker_cannot_read_the_stream_through_the_consumer_of_the_server(
    bare: BareWorker, server: Client, stream: str
) -> None:
    await server.jetstream().add_consumer(stream, ConsumerConfig(durable_name="server"))
    await bare.client.publish(f"$JS.API.CONSUMER.MSG.NEXT.{stream}.server", b"1")
    assert "permissions violation for publish" in await bare.refusal()


async def test_a_worker_takes_and_confirms_a_task_and_does_no_more_with_the_queue(
    bare: BareWorker, server: Client, tasks: str, subject_prefix: str
) -> None:
    queue = await bare.client.jetstream().pull_subscribe_bind(TASK_CONSUMER, tasks)
    subject = tasks_of_pool(prefix=subject_prefix)
    await server.jetstream().publish(subject, b"a task")
    (message,) = await queue.fetch(1, timeout=2)
    await message.ack_sync()
    assert (await server.jetstream().stream_info(tasks)).state.messages == 0

    for refused in (
        subject,
        f"$JS.API.CONSUMER.MSG.NEXT.{tasks}.other",
        f"$JS.API.CONSUMER.INFO.{tasks}.{TASK_CONSUMER}",
        f"$JS.API.STREAM.PURGE.{tasks}",
        f"$JS.API.STREAM.MSG.GET.{tasks}",
    ):
        await bare.client.publish(refused, b"")
        assert "permissions violation for publish" in await bare.refusal()


@pytest.mark.parametrize(
    "subject", ["{prefix}.events.>", "{prefix}.tasks.>", ">", "_INBOX_SERVER.>"]
)
async def test_a_worker_cannot_subscribe_to_the_events(
    subject: str,
    bare: BareWorker,
    worker: WorkerConnection,
    stream: str,
    event: Event,
    subject_prefix: str,
) -> None:
    received: list[Msg] = []

    async def keep(message: Msg) -> None:
        received.append(message)

    await bare.client.subscribe(subject.format(prefix=subject_prefix), cb=keep)
    assert "permissions violation for subscription" in await bare.refusal()
    await worker.report(event)
    await bare.client.flush()
    assert received == []


async def test_a_worker_cannot_overhear_what_the_server_reads(
    bare: BareWorker,
    worker: WorkerConnection,
    server: Client,
    stream: str,
    event: Event,
) -> None:
    received: list[bytes] = []

    async def keep(message: Msg) -> None:
        received.append(message.data)

    await bare.client.subscribe("_INBOX.>", cb=keep)
    await bare.client.flush()
    await worker.report(event)
    subscription = await server.jetstream().pull_subscribe("", "server", stream)
    (message,) = await subscription.fetch(1, timeout=1)
    assert message.data == event_to_bytes(event)
    await bare.client.flush()
    await asyncio.sleep(0.1)
    assert event_to_bytes(event) not in received


@pytest.mark.parametrize(
    "subject",
    ["{prefix}.commands.stop", "{prefix}", "_INBOX.a", "_INBOX_SERVER.a", "$JS.ACK.a"],
)
async def test_a_worker_cannot_publish_elsewhere(
    subject: str, bare: BareWorker, subject_prefix: str
) -> None:
    await bare.client.publish(subject.format(prefix=subject_prefix), b"text")
    assert "permissions violation for publish" in await bare.refusal()


async def test_the_server_cannot_report_an_event(
    server: Client, stream: str, event: Event, subject_prefix: str
) -> None:
    subject = events_of_agent(event.run_id, event.agent_id, subject_prefix)
    await server.publish(subject, event_to_bytes(event))
    await server.flush()
    info = await server.jetstream().stream_info(stream)
    assert info.state.messages == 0
