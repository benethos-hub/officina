"""What is stored about the confirmed result of a thread."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_server.shared.users import Named


@dataclass(frozen=True)
class MadeRequest:
    """A request to merge at the Git server of a project."""

    number: int
    address: str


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
    # The user who confirmed it. Missing when the coordinator did.
    confirmed_by_user: Named | None = None
    # Why it stays beside that branch or has no request to merge, and what the agent
    # said about it.
    reason: ResultReason | None
    said: str | None
    request_to_merge: MadeRequest | None = None
