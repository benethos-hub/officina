"""Do a piece of work at the start and again and again."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress

_log = logging.getLogger(__name__)


async def repeat(
    do: Callable[[], Awaitable[None]],
    stop: asyncio.Event,
    *,
    interval: float,
    failure: str,
) -> None:
    """Do something at intervals until ``stop`` is set. A failure is only logged."""
    while not stop.is_set():
        try:
            await do()
        except Exception as error:
            _log.warning("%s: %s", failure, type(error).__name__)
        with suppress(TimeoutError):
            async with asyncio.timeout(interval):
                await stop.wait()
