"""The connection of a worker to the server, over NATS.

This is the only module of the package that imports ``nats``. Each way it
can fail ends in a ``ServerConnectionError`` with one plain sentence. The
sentence never holds the address or the password.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from nats.aio.client import Client
from nats.errors import Error as NatsError
from nats.js.errors import APIError, NoStreamResponseError

from agent_xt_common import subjects
from agent_xt_common.events import ID_HEADER, Event, event_to_bytes

_log = logging.getLogger(__name__)


class ServerConnectionError(Exception):
    """The server could not be reached or did not do what it was asked."""


class WorkerConnection:
    """An open connection. ``connect`` makes one."""

    def __init__(self, client: Client, prefix: str, timeout: float) -> None:
        self._client = client
        self._prefix = prefix
        self._timeout = timeout

    async def report(self, event: Event) -> None:
        """Hand an event to JetStream and wait until it is stored.

        The message carries the id of the event. An event that is reported
        again is stored once.
        """
        try:
            await self._client.jetstream().publish(
                subjects.events_of_agent(event.run_id, event.agent_id, self._prefix),
                event_to_bytes(event),
                timeout=self._timeout,
                headers={ID_HEADER: str(event.id)},
            )
        except NoStreamResponseError:
            raise ServerConnectionError("No stream stores the event.") from None
        except APIError:
            raise ServerConnectionError("The stream refused the event.") from None
        except TimeoutError:
            raise ServerConnectionError(
                "The stream did not confirm the event in time."
            ) from None
        except NatsError as error:
            raise _broken(error) from None


def _broken(error: Exception) -> ServerConnectionError:
    return ServerConnectionError(
        f"The connection to NATS failed: {type(error).__name__}."
    )


@asynccontextmanager
async def connect(
    address: str,
    user: str,
    password: str,
    prefix: str = subjects.DEFAULT_PREFIX,
    *,
    timeout: float = 5.0,
) -> AsyncIterator[WorkerConnection]:
    """Connect to NATS as a worker and close the connection at the end.

    ``timeout`` is the longest wait in seconds, for the connection and for
    each answer. A connection that is lost later is joined again.
    """
    subjects.all_events(prefix)  # Refuses a prefix that is no token.
    client = Client()
    try:
        await _open(client, address, user, password, timeout)
        yield WorkerConnection(client, prefix, timeout)
    finally:
        # Also after a failure: a refused connection still holds its socket.
        await client.close()


async def _open(
    client: Client, address: str, user: str, password: str, timeout: float
) -> None:
    refused = False

    async def note(error: Exception) -> None:
        nonlocal refused
        refused = "authorization violation" in str(error).lower()
        _log.warning("NATS reported an error: %s", type(error).__name__)

    try:
        async with asyncio.timeout(timeout):
            await client.connect(
                address,
                user=user,
                password=password,
                error_cb=note,
                # NATS tries again without an end. The timeout ends the
                # first attempts.
                max_reconnect_attempts=-1,
            )
    except TimeoutError:
        if refused:
            raise ServerConnectionError(
                "NATS refused the user or its password."
            ) from None
        raise ServerConnectionError("NATS did not answer in time.") from None
    except (NatsError, OSError, ValueError) as error:
        raise _broken(error) from None
