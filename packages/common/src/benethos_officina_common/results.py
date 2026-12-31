"""What the HTTP API says about the confirmed result of a thread."""

from __future__ import annotations

from pydantic import BaseModel

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_common.users import NamedUser


class MadeRequest(BaseModel):
    """A request to merge that was made at the Git server of a project."""

    number: int
    # The address of its page.
    address: str


class ResultOfThread(BaseModel):
    """What became of the result of a thread."""

    state: ResultState
    # The commit that was brought in or pushed, or was to be.
    commit: str | None
    # The branch that threads start from, once a worker looked it up.
    start_branch: str | None
    # Why the result is beside that branch or has no request to merge, and what the
    # agent said about it. Both are missing in any other state, and the words also when
    # no agent said something.
    reason: ResultReason | None = None
    said: str | None = None
    # The user who confirmed it, or who asked for it once more. Missing too when
    # the thread was closed without confirming it.
    confirmed_by_user: NamedUser | None = None
    # There in the state "requested" alone. Nobody looks what became of it there.
    request_to_merge: MadeRequest | None = None
