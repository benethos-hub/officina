"""Take what an open page is told, for the tests of the server."""

from __future__ import annotations

import asyncio

from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_server.domain.runs.live import Change, Changes


async def told(changes: Changes) -> list[Change | RequestSign]:
    """Take everything that a listener gets, until it waits for more.

    It asks the listener itself whether there is more to take. A limit of time would
    cut off a listener that still reads the lists on a busy machine.
    """
    found: list[Change | RequestSign] = []
    while changes._filled.is_set():
        coming = asyncio.ensure_future(changes.next())
        while changes._filled.is_set() and not coming.done():
            await asyncio.wait({coming}, timeout=0.01)
        if not coming.done():
            coming.cancel()
            break
        found.append(coming.result())
    return found
