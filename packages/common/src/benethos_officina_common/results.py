"""What the HTTP API says about the confirmed result of a thread."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from benethos_officina_common.messaging.requests_to_merge import MAX_PAGE_ADDRESS
from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_common.texts import MAX_NUMBER
from benethos_officina_common.users import NamedUser


class MadeRequest(BaseModel):
    """A request to merge at the Git server of a project."""

    number: Annotated[int, Field(ge=1, le=MAX_NUMBER)]
    # The address of its page.
    address: Annotated[str, Field(max_length=MAX_PAGE_ADDRESS)]


class ResultOfThread(BaseModel):
    """What became of the result of a thread."""

    state: ResultState
    # Whether the result was taken, which means that it was confirmed.
    taken: bool
    # The commit that was brought in or pushed, or was to be.
    commit: str | None
    # The branch that threads start from, once a worker looked it up.
    start_branch: str | None
    # Why the result is beside that branch or has no request to merge, and what the
    # agent said about it. Both are missing in any other state, and the words also when
    # no agent said something.
    reason: ResultReason | None = None
    said: str | None = None
    # The user who confirmed it. Asking for it once more changes that only where nobody
    # had confirmed it. Missing when the coordinator did, and when nobody did.
    confirmed_by_user: NamedUser | None = None
    # There in the state "requested", and with the reason "made_before", where this
    # server did not make it. Nobody looks what became of it.
    request_to_merge: MadeRequest | None = None
    # The place of the last run that it counts for, when the thread was opened again
    # since. Missing for the result of now.
    counts_to: int | None = None
