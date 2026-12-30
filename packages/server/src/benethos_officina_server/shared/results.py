"""What is stored about the confirmed result of a thread."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from benethos_officina_common.states import ResultReason, ResultState


@dataclass(frozen=True, kw_only=True)
class StoredResult:
    """What became of the confirmed result of a thread."""

    state: ResultState
    # Whether it was confirmed. Of some older threads nobody can say it any more.
    taken: bool | None
    commit: str | None
    # The branch that threads start from, once a worker looked it up.
    start_branch: str | None
    asked_at: datetime
    # Why it stays beside that branch, and what the agent said about it.
    reason: ResultReason | None
    said: str | None
