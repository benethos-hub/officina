"""What the HTTP API says about the confirmed result of a thread."""

from __future__ import annotations

from pydantic import BaseModel

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_common.users import NamedUser


class ResultOfThread(BaseModel):
    """What became of the result of a thread."""

    state: ResultState
    # The commit that was brought in or was to be.
    commit: str | None
    # The branch that threads start from, once a worker looked it up.
    start_branch: str | None
    # Why the result is beside that branch, and what the agent said about it. Both are
    # missing in any other state, and the words also when no agent said something.
    reason: ResultReason | None = None
    said: str | None = None
    # The user who confirmed it, or who asked once more to bring it in. Missing too when
    # the thread was closed without confirming it.
    confirmed_by_user: NamedUser | None = None
