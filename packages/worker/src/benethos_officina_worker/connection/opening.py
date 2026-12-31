"""Open the connection and close it."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from uuid import UUID

from nats.aio.client import Client
from nats.aio.msg import Msg
from nats.errors import Error as NatsError

from benethos_officina_common.messaging import subjects
from benethos_officina_worker.connection.errors import broken
from benethos_officina_worker.connection.requests import Requests
from benethos_officina_worker.connection.tasks import TakenTask, Tasks
from benethos_officina_worker.shared.errors import ServerConnectionError

_log = logging.getLogger(__name__)


class WorkerConnection(Requests):
    """An open connection. ``connect`` makes one."""

    def __init__(
        self, client: Client, prefix: str, *, timeout: float, patience: float
    ) -> None:
        super().__init__(client, prefix, timeout=timeout, patience=patience)
        self._tasks = Tasks(client, prefix, timeout)

    async def next_task(self, wait: float) -> TakenTask | None:
        """Take the next task, or return ``None`` when none comes in time."""
        return await self._tasks.next(wait)

    @asynccontextmanager
    async def stop_of(self, agent_id: UUID) -> AsyncIterator[asyncio.Event]:
        """Listen for the stop of an agent. The event is set once the server tells it.

        A connection that cannot listen now sets it never. The next request says then
        that the turn is over.
        """
        stopped = asyncio.Event()

        async def hear(_: Msg) -> None:
            stopped.set()

        listening = None
        with suppress(NatsError):
            listening = await self._client.subscribe(
                subjects.agent_stopped(agent_id, self._prefix), cb=hear
            )
        try:
            yield stopped
        finally:
            if listening is not None:
                with suppress(NatsError):
                    await listening.unsubscribe()


@asynccontextmanager
async def connect(
    address: str,
    user: str,
    password: str,
    prefix: str = subjects.DEFAULT_PREFIX,
    *,
    timeout: float = 5.0,
    patience: float = 60.0,
) -> AsyncIterator[WorkerConnection]:
    """Connect to NATS as a worker and close the connection at the end.

    ``timeout`` is the longest wait in seconds, for the connection and for
    each answer. A connection that is lost later is joined again, and what the
    server is asked meanwhile is asked again for ``patience`` seconds.
    """
    subjects.all_events(prefix)  # Refuses a prefix that is no token.
    client = Client()
    try:
        await _open(client, address, user, password, timeout)
        yield WorkerConnection(client, prefix, timeout=timeout, patience=patience)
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
        raise broken(error) from None
