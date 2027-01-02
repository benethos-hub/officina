"""The connection of the server to NATS."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from nats.aio.client import Client
from nats.errors import Error as NatsError

# A worker may read everything under _INBOX. The replies to the server
# arrive elsewhere, so a worker cannot read the events along.
_INBOX_PREFIX = "_INBOX_SERVER"

_log = logging.getLogger(__name__)


class MessagingError(Exception):
    """NATS could not be reached. The text never holds address or password."""


async def _note(error: Exception) -> None:
    _log.warning("NATS reported an error: %s", type(error).__name__)


@asynccontextmanager
async def connect(
    address: str, user: str, password: str, *, timeout: float = 5.0
) -> AsyncIterator[Client]:
    """Connect to NATS as the server and close the connection at the end.

    A connection that is lost later is joined again.
    """
    client = Client()
    try:
        try:
            async with asyncio.timeout(timeout):
                await client.connect(
                    address,
                    user=user,
                    password=password,
                    error_cb=_note,
                    inbox_prefix=_INBOX_PREFIX,
                    max_reconnect_attempts=-1,
                )
        except (TimeoutError, NatsError, OSError, ValueError) as error:
            raise MessagingError(
                f"The server cannot connect to NATS: {type(error).__name__}."
            ) from None
        yield client
    finally:
        # Also after a failure: a refused connection still holds its socket.
        await client.close()


async def wait_until_known(client: Client) -> None:
    """Return once NATS knows all that the client sent, such as a subscription.

    Without this a message of another connection can come before the subscription.
    It is lost then.
    """
    # The client can send the first round trip before what still waits to be sent.
    await client.flush()
    await client.flush()
