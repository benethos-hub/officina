"""Keep what was asked of a device until its answer comes.

It is kept in memory. A restart forgets it, and the person begins again.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from uuid import UUID

from benethos_officina_server.domain.users.passkeys import Asked

_WITHIN = 5 * 60.0


class Questions:
    """The newest question of each session, or of each sign-in that waits."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._kept: dict[UUID, tuple[Asked, float]] = {}

    def keep(self, asks: UUID, asked: Asked) -> None:
        now = self._clock()
        self._kept = {of: one for of, one in self._kept.items() if one[1] > now}
        self._kept[asks] = (asked, now + _WITHIN)

    def take(self, asks: UUID) -> Asked | None:
        """Return a question and forget it. So an answer counts once."""
        asked, until = self._kept.pop(asks, (None, 0.0))
        return asked if until > self._clock() else None
