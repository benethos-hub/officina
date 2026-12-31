"""The server connects to NATS and makes its stream."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import uuid4

import nats
import pytest
from nats.aio.client import Client
from nats.js import JetStreamContext
from nats.js.errors import ServiceUnavailableError

from benethos_officina_server.data.messaging.connection import MessagingError, connect
from benethos_officina_server.data.messaging.consumer import Consumer
from benethos_officina_server.data.messaging.stream import create_stream, stream_name


def test_the_stream_is_named_after_a_prefix_of_its_own() -> None:
    assert stream_name("officina") == "EVENTS"
    assert stream_name("t1") == "EVENTS_t1"


@pytest.fixture
async def as_worker(
    nats_address: str, nats_worker: tuple[str, str]
) -> AsyncIterator[JetStreamContext]:
    """What a worker sends events with. The server itself may not."""
    user, password = nats_worker
    client = await nats.connect(nats_address, user=user, password=password)
    yield client.jetstream()
    await client.close()


async def test_a_second_start_keeps_the_events_and_takes_a_new_size(
    nats_client: Client, as_worker: JetStreamContext, stream: str, subject_prefix: str
) -> None:
    jetstream = nats_client.jetstream()
    before = await jetstream.stream_info(stream)
    assert before.config.subjects == [f"{subject_prefix}.events.>"]
    assert (before.config.max_age, before.config.max_bytes) == (0, 1024 * 1024)
    assert before.config.duplicate_window == 120
    for number in range(3):
        await as_worker.publish(f"{subject_prefix}.events.{number}", b"a" * 2_000)

    # Also a size that is below what is there drops nothing.
    for size in (2**21, 1024):
        await create_stream(nats_client, subject_prefix, max_bytes=size)
        after = await jetstream.stream_info(stream)
        assert after.config == before.config.evolve(max_bytes=size)
        assert after.state.messages == 3


async def test_a_full_stream_takes_no_event_and_loses_none(
    nats_client: Client, as_worker: JetStreamContext, stream: str, subject_prefix: str
) -> None:
    await create_stream(nats_client, subject_prefix, max_bytes=3_000)
    jetstream = nats_client.jetstream()
    subject = f"{subject_prefix}.events.a"
    await as_worker.publish(subject, b"first".ljust(2_000))
    with pytest.raises(ServiceUnavailableError):
        await as_worker.publish(subject, b"second".ljust(2_000))
    consumer = Consumer(nats_client, stream, "server")
    await consumer.open()
    try:
        message = await consumer.next(1)
        assert message is not None
        assert message.data.startswith(b"first")
        await message.ack_sync()
    finally:
        await consumer.close()
    # What was read makes room.
    assert (await jetstream.stream_info(stream)).state.messages == 0
    await as_worker.publish(subject, b"second".ljust(2_000))


async def test_a_stream_of_an_earlier_version_is_refused(
    nats_client: Client, subject_prefix: str
) -> None:
    name = stream_name(subject_prefix)
    await nats_client.jetstream().add_stream(
        name=name, subjects=[f"{subject_prefix}.events.>"]
    )
    with pytest.raises(MessagingError, match=f"The stream {name} belongs to another"):
        await create_stream(nats_client, subject_prefix, max_bytes=3_000)


async def test_a_refused_connection_does_not_name_the_password(
    nats_address: str,
) -> None:
    wrong = uuid4().hex
    with pytest.raises(MessagingError) as failure:
        async with connect(nats_address, "server", wrong, timeout=0.3):
            pass
    assert wrong not in str(failure.value)
