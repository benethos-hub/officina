"""A reported event is stored once, or the worker learns that it is not."""

from __future__ import annotations

import asyncio

import pytest
from nats.aio.client import Client
from nats.js.api import DiscardPolicy, StreamConfig

from benethos_officina_common.messaging.events import ID_HEADER, Event, event_to_bytes
from benethos_officina_common.messaging.subjects import events_of_agent
from benethos_officina_worker.connection.opening import WorkerConnection, connect
from benethos_officina_worker.shared.errors import (
    ConnectionGoneError,
    ServerConnectionError,
)


async def test_a_reported_event_is_in_the_stream(
    worker: WorkerConnection,
    server: Client,
    stream: str,
    event: Event,
    subject_prefix: str,
) -> None:
    await worker.report(event)
    message = await server.jetstream().get_msg(stream, seq=1)
    assert message.subject == events_of_agent(
        event.run_id, event.agent_id, subject_prefix
    )
    assert message.data == event_to_bytes(event)
    assert message.headers == {ID_HEADER: str(event.id)}


async def test_an_event_reported_twice_is_stored_once(
    worker: WorkerConnection, server: Client, stream: str, event: Event
) -> None:
    await worker.report(event)
    await worker.report(event)
    info = await server.jetstream().stream_info(stream)
    assert info.state.messages == 1


async def test_an_event_that_no_stream_stores_ends_in_an_error(
    worker: WorkerConnection, event: Event
) -> None:
    with pytest.raises(ServerConnectionError, match="No stream stores"):
        await worker.report(event)


async def test_an_event_that_the_stream_refuses_ends_in_an_error(
    worker: WorkerConnection, server: Client, stream: str, event: Event
) -> None:
    info = await server.jetstream().stream_info(stream)
    config = StreamConfig(name=stream, subjects=info.config.subjects, max_msg_size=10)
    await server.jetstream().update_stream(config)
    with pytest.raises(ServerConnectionError, match="refused the event"):
        await worker.report(event)


async def test_an_event_waits_for_a_full_stream(
    server: Client,
    stream: str,
    event: Event,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
) -> None:
    jetstream = server.jetstream()
    subjects = (await jetstream.stream_info(stream)).config.subjects
    size = 1_000
    config = StreamConfig(
        name=stream, subjects=subjects, max_bytes=size, discard=DiscardPolicy.NEW
    )
    await jetstream.update_stream(config)
    async with connect(
        nats_address, *nats_worker, subject_prefix, timeout=2, patience=10
    ) as worker:
        full = f"{subject_prefix}.events.a"
        await worker._client.jetstream().publish(full, b"a" * (size - 200))
        reported = asyncio.create_task(worker.report(event))
        await asyncio.sleep(0.3)
        assert not reported.done()
        await jetstream.purge_stream(stream)
        await reported
    message = await jetstream.get_msg(stream, seq=2)
    assert message.data == event_to_bytes(event)


async def test_a_closed_connection_ends_in_an_error(
    worker: WorkerConnection, event: Event
) -> None:
    await worker._client.close()
    # Nothing opens it again, so nobody waits for that.
    with pytest.raises(ConnectionGoneError):
        await worker.report(event)
