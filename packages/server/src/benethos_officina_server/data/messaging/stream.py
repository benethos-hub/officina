"""The stream that keeps the events until the server has read them."""

from __future__ import annotations

from nats.aio.client import Client
from nats.js.api import RetentionPolicy, StorageType, StreamConfig
from nats.js.errors import NotFoundError

from benethos_officina_common.messaging.subjects import DEFAULT_PREFIX, all_events

# How long the stream knows the id of a message, in seconds.
DUPLICATE_WINDOW = 120


def stream_name(prefix: str) -> str:
    """Return the name of the stream for the subjects with a prefix."""
    return "EVENTS" if prefix == DEFAULT_PREFIX else f"EVENTS_{prefix}"


async def create_stream(
    client: Client, prefix: str, *, max_age: float, max_bytes: int
) -> str:
    """Create the stream when it is missing and return its name.

    It drops the oldest messages past an age in seconds or a size. A stream
    that exists stays as it is.
    """
    name = stream_name(prefix)
    await create_when_missing(
        client,
        StreamConfig(
            name=name,
            subjects=[all_events(prefix)],
            storage=StorageType.FILE,
            retention=RetentionPolicy.LIMITS,
            max_age=max_age,
            max_bytes=max_bytes,
            duplicate_window=DUPLICATE_WINDOW,
        ),
    )
    return name


async def create_when_missing(client: Client, config: StreamConfig) -> None:
    """Create a stream. One with the same name stays as it is."""
    jetstream = client.jetstream()
    try:
        await jetstream.stream_info(str(config.name))
    except NotFoundError:
        await jetstream.add_stream(config)
