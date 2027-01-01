"""Say to the server that this worker is there and what it can do."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Collection
from contextlib import asynccontextmanager
from uuid import uuid4

from benethos_officina_common.messaging.signs import (
    MAX_LISTED,
    WORKER_SIGN_INTERVAL,
    WorkerSign,
)
from benethos_officina_common.texts import is_given_id
from benethos_officina_worker.copies.copies import Copies

_log = logging.getLogger(__name__)


def sign_of(
    models: Collection[str],
    copies: Copies,
    *,
    searches: bool,
) -> WorkerSign:
    """Return what a worker says of itself."""
    # The settings take a name that no type can give. Nobody asks for that model.
    named = sorted(name for name in models if is_given_id(name))
    return WorkerSign(
        worker_id=uuid4(),
        models=tuple(named[:MAX_LISTED]),
        searches_web=searches,
        runs_commands=copies.runs_commands,
        repositories=copies.has_repositories,
    )


class Presence:
    """Sends the signs of a worker. ``sign`` says what stays the same."""

    def __init__(
        self,
        sign: WorkerSign,
        send: Callable[[WorkerSign], Awaitable[None]],
        *,
        interval: float = WORKER_SIGN_INTERVAL,
    ) -> None:
        self._sign = sign
        self._send = send
        self._interval = interval

    @asynccontextmanager
    async def shown(self) -> AsyncIterator[None]:
        """Send signs until the block ends, and one that says that it leaves."""
        sending = asyncio.create_task(self._send_signs())
        try:
            yield
        finally:
            sending.cancel()
            # What cancels this task itself meanwhile has to come through.
            await asyncio.gather(sending, return_exceptions=True)
            await self._send(self._sign.model_copy(update={"leaves": True}))

    async def _send_signs(self) -> None:
        while True:
            try:
                await self._send(self._sign)
            except Exception as error:
                _log.warning("A sign was not sent: %s", type(error).__name__)
            await asyncio.sleep(self._interval)
