"""The stream that keeps the events until the server has read them."""

from __future__ import annotations

from nats.aio.client import Client
from nats.js.api import (
    DiscardPolicy,
    RetentionPolicy,
    StorageType,
    StreamConfig,
    StreamInfo,
)
from nats.js.errors import NotFoundError

from benethos_officina_common.messaging.subjects import DEFAULT_PREFIX, all_events
from benethos_officina_server.data.messaging.connection import MessagingError

# How long the stream knows the id of a message, in seconds.
DUPLICATE_WINDOW = 120


def stream_name(prefix: str) -> str:
    """Return the name of the stream for the subjects with a prefix."""
    return "EVENTS" if prefix == DEFAULT_PREFIX else f"EVENTS_{prefix}"


async def create_stream(client: Client, prefix: str, *, max_bytes: int) -> str:
    """Create the stream when it is missing and return its name.

    An event leaves it once the server has read it. At its size it takes no further one.
    A stream that exists takes over a new size.
    """
    name = stream_name(prefix)
    config = StreamConfig(
        name=name,
        subjects=[all_events(prefix)],
        storage=StorageType.FILE,
        retention=RetentionPolicy.WORK_QUEUE,
        discard=DiscardPolicy.NEW,
        max_bytes=max_bytes,
        duplicate_window=DUPLICATE_WINDOW,
    )
    there = await create_when_missing(client, config)
    if there is None:
        return name
    if there.config.retention != RetentionPolicy.WORK_QUEUE:
        # NATS changes this for no stream. What was read would fill it up.
        raise MessagingError(
            f"The stream {name} belongs to another version of the server. Remove it."
        )
    await client.jetstream().update_stream(config)
    return name


async def create_when_missing(
    client: Client, config: StreamConfig
) -> StreamInfo | None:
    """Create a stream. Return one with the same name as it is, or ``None``."""
    jetstream = client.jetstream()
    try:
        return await jetstream.stream_info(str(config.name))
    except NotFoundError:
        await jetstream.add_stream(config)
        return None
