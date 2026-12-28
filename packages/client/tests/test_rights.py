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
from nats.js.api import ConsumerConfig
from nats.js.errors import NotFoundError

from agent_xt_client.connection import RunRefusedError, WorkerConnection
from agent_xt_common.events import Event, event_to_bytes
from agent_xt_common.requests import RunRefused, answer_to_bytes
from agent_xt_common.subjects import all_events, events_of_agent, open_run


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


async def test_a_worker_reports_an_event_and_opens_a_run(
    worker: WorkerConnection,
    server: Client,
    stream: str,
    event: Event,
    subject_prefix: str,
) -> None:
    async def refuse(message: Msg) -> None:
        await message.respond(answer_to_bytes(RunRefused(reason="A test.")))

    await server.subscribe(open_run(subject_prefix), cb=refuse)
    await server.flush()
    await worker.report(event)
    with pytest.raises(RunRefusedError, match="A test."):
        await worker.open_run("Read a file.")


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


@pytest.mark.parametrize("subject", ["{prefix}.events.>", ">", "_INBOX_SERVER.>"])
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
