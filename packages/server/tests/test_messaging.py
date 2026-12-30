"""The server connects to NATS and makes its stream."""

from __future__ import annotations

from uuid import uuid4

import pytest
from nats.aio.client import Client

from benethos_officina_server.data.messaging.connection import MessagingError, connect
from benethos_officina_server.data.messaging.stream import create_stream, stream_name


def test_the_stream_is_named_after_a_prefix_of_its_own() -> None:
    assert stream_name("officina") == "EVENTS"
    assert stream_name("t1") == "EVENTS_t1"


async def test_a_second_start_leaves_the_stream_as_it_is(
    nats_client: Client, stream: str, subject_prefix: str
) -> None:
    before = (await nats_client.jetstream().stream_info(stream)).config
    assert before.subjects == [f"{subject_prefix}.events.>"]
    assert (before.max_age, before.max_bytes) == (600, 1024 * 1024)
    assert before.duplicate_window == 120

    assert (
        await create_stream(nats_client, subject_prefix, max_age=900, max_bytes=2**21)
        == stream
    )
    assert (await nats_client.jetstream().stream_info(stream)).config == before


async def test_a_refused_connection_does_not_name_the_password(
    nats_address: str,
) -> None:
    wrong = uuid4().hex
    with pytest.raises(MessagingError) as failure:
        async with connect(nats_address, "server", wrong, timeout=0.3):
            pass
    assert wrong not in str(failure.value)
