"""Keep the newest sign of each worker, in memory alone.

A server that starts anew knows no worker until each one has sent its next sign.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

from benethos_officina_common.messaging.signs import (
    WORKER_SIGN_INTERVAL,
    WORKER_SIGN_LASTS,
    WorkerSign,
)


@dataclass(frozen=True)
class KnownWorker:
    sign: WorkerSign
    first_seen_at: datetime
    last_seen_at: datetime
    # By a clock that nobody sets.
    heard: float


class Workers:
    def __init__(self) -> None:
        self.started_at = datetime.now(UTC)
        self._started = time.monotonic()
        self._known: dict[UUID, KnownWorker] = {}

    async def take(self, sign: WorkerSign) -> None:
        """Keep a sign in place of the one before, or forget a worker that leaves."""
        if sign.leaves:
            self._known.pop(sign.worker_id, None)
            return
        now, heard = datetime.now(UTC), time.monotonic()
        before = self._known.get(sign.worker_id)
        if before is None:
            self._known[sign.worker_id] = KnownWorker(sign, now, now, heard)
        else:
            self._known[sign.worker_id] = replace(
                before, sign=sign, last_seen_at=now, heard=heard
            )

    def there(self) -> list[KnownWorker]:
        """Return the workers whose last sign still counts, the first one first."""
        oldest = time.monotonic() - WORKER_SIGN_LASTS
        self._known = {
            worker_id: one
            for worker_id, one in self._known.items()
            if one.heard >= oldest
        }
        return list(self._known.values())

    @property
    def has_heard_all(self) -> bool:
        """Say whether every worker had the time to send a sign since the start."""
        # A little more, since a connection to NATS that was lost has to come back.
        return time.monotonic() - self._started > WORKER_SIGN_INTERVAL * 1.5
