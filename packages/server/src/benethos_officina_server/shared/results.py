"""What is stored about the confirmed result of a thread."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_server.shared.users import Named

# An agent or a worker still does something with the result.
ON_THEIR_WAY = (ResultState.WAITING, ResultState.JOINING, ResultState.REQUESTING)
# It is where its project wants it.
ARRIVED = (ResultState.BROUGHT_IN, ResultState.REQUESTED, ResultState.PUSHED)


@dataclass(frozen=True)
class MadeRequest:
    """A request to merge at the Git server of a project."""

    number: int
    address: str


@dataclass(frozen=True, kw_only=True)
class StoredResult:
    """What became of the confirmed result of a thread."""

    state: ResultState
    # Whether it was confirmed. That of a thread that was given up was not.
    taken: bool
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
    # The place of the last run that it counts for, when the thread was opened again
    # since. Missing for the result of now.
    counts_to: int | None = None
