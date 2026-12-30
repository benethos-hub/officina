"""A message of the stream is told apart from an answer of NATS itself."""

from __future__ import annotations

import time

import pytest
from nats.aio.client import Client
from nats.aio.msg import Msg

from benethos_officina_server.data.messaging.consumer import (
    Consumer,
    NoMessagesError,
    is_from_stream,
)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("$JS.ACK.EVENTS.server.1.1.1.1.0", True),
        ("", False),
        ("_INBOX.a", False),
        ("$JS.API.CONSUMER.MSG.NEXT.EVENTS.server", False),
    ],
)
def test_the_reply_tells_where_a_message_comes_from(
    reply: str, expected: bool, nats_client: Client
) -> None:
    message = Msg(nats_client, reply=reply, headers={"Status": "408"})
    assert is_from_stream(message) is expected


async def test_an_empty_stream_gives_nothing_after_the_whole_wait(
    nats_client: Client, stream: str
) -> None:
    consumer = Consumer(nats_client, stream, "server")
    await consumer.open()
    before = time.monotonic()
    assert await consumer.next(0.2) is None
    assert time.monotonic() - before > 0.15
    await consumer.close()


async def test_a_missing_consumer_is_an_error(nats_client: Client, stream: str) -> None:
    consumer = Consumer(nats_client, stream, "server")
    with pytest.raises(RuntimeError, match="not open"):
        await consumer.next(0.2)
    await consumer.open()
    await nats_client.jetstream().delete_consumer(stream, "server")
    with pytest.raises(NoMessagesError, match="status 503"):
        await consumer.next(0.2)
    await consumer.close()
