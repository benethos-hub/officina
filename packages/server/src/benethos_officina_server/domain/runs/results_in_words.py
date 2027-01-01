"""Say in words what became of the result of a thread. The coordinator reads them."""

from __future__ import annotations

from typing import Final

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_server.domain.bringing_in import (
    moves_start,
    server_for_requests,
)
from benethos_officina_server.shared.projects import Project
from benethos_officina_server.shared.results import StoredResult

WHAT_BECAME: Final = {
    ResultState.NOT_ASKED: "Its result was not brought into the start of new threads.",
    ResultState.WAITING: "Its result is confirmed and waits for a worker.",
    ResultState.JOINING: "The start of new threads holds other work. An agent brings"
    " its result together with that.",
    ResultState.BROUGHT_IN: "New threads start with its result.",
    ResultState.BESIDE: "Its result was not brought in.",
    ResultState.IN_USE: "Its result was not brought in. The branch that new threads"
    " start from is in use in the repository.",
    ResultState.NOTHING: "It left nothing to bring in.",
    ResultState.FAILED: "Its result was not brought in, since no worker could do it.",
    ResultState.REQUESTING: "Its result is being pushed to the Git server.",
    ResultState.REQUESTED: "A request to merge its result was made at the Git server."
    " What became of it there is not known here.",
    ResultState.PUSHED: "Its result was pushed to the Git server. A person makes the"
    " request to merge it there.",
    ResultState.NOT_REQUESTED: "There is no request to merge for its result.",
}

# Why a result stayed out.
WHY_OUT: Final = {
    ResultReason.NO_AGENT: "The start of new threads holds other work, and there is no"
    " type of agent that brings both together.",
    ResultReason.NOT_FINISHED: "The start of new threads holds other work. The agent"
    " that was to bring both together or to check it did not finish.",
    ResultReason.GAVE_UP: "The start of new threads holds other work. An agent could"
    " not bring both together.",
    ResultReason.TESTS_FAILED: "The start of new threads holds other work. The tests"
    " failed after an agent had brought both together.",
    ResultReason.WORK_MISSING: "The start of new threads holds other work. What an"
    " agent made of both does not hold the work of this thread.",
    ResultReason.REFUSED: "The start of new threads holds other work. A second agent"
    " found something wrong in how both were brought together.",
    ResultReason.UNSURE: "The start of new threads holds other work. A second agent"
    " could not say whether both were brought together well.",
    ResultReason.MOVED_AGAIN: "The start of new threads moved again each time an agent"
    " had brought both together.",
}

# Why there is no request to merge.
WHY_NO_REQUEST: Final = {
    ResultReason.NO_AGENT: "There is no type of agent that makes a request to merge.",
    ResultReason.NOT_FINISHED: "The agent that was to make the request to merge did not"
    " finish.",
    ResultReason.NO_REQUEST: "The Git server shows no request to merge for the result.",
    ResultReason.NOT_PUSHED: "The branch at the Git server is not at the commit of the"
    " result.",
    ResultReason.REMOTE_SILENT: "The Git server did not answer.",
    ResultReason.MADE_BEFORE: "No new request to merge was made. The Git server had one"
    " at the commit of the result already.",
    ResultReason.TARGET_REFUSED: "The branch to merge into has a name that no command"
    " is to hold. The settings of the project can name another one.",
    ResultReason.CONFIRMED_BEFORE: "The result was confirmed before the project named"
    " this Git server, so it was not pushed there.",
}

# Where a new thread finds a taken result that goes nowhere.
NOT_MOVED: Final = (
    "The project does not move the branch that new threads start from. So a new thread"
    " does not find the result there."
)
NO_REPOSITORY: Final = (
    "The project has no repository. What its agents saved stays in the files of the"
    " project, and new threads find it there."
)
_ONCE_MERGED = "A new thread finds the result once somebody merged it there."


def why_in_words(result: StoredResult) -> str | None:
    """Say why a result stayed out or has no request to merge, if it is so."""
    if result.reason is None:
        return None
    not_requested = result.state == ResultState.NOT_REQUESTED
    return (WHY_NO_REQUEST if not_requested else WHY_OUT)[result.reason]


def taken_before_in_words(
    result: StoredResult, *, has_repository: bool, given_up: bool = False
) -> str:
    """Say what was taken of a thread before somebody opened it again.

    With ``given_up`` the thread is closed, and nobody took what came after that.
    """
    parts = [f"Its result was taken after run {result.counts_to}."]
    if has_repository:
        parts.append(why_in_words(result) or WHAT_BECAME[result.state])
    if result.request_to_merge is not None:
        parts.append(f"Its address is {result.request_to_merge.address}.")
    parts.append(
        "What came after that run was not taken."
        if given_up
        else "The thread was opened again since. What a run after that one leaves is"
        " confirmed anew."
    )
    return " ".join(parts)


def decided_in_words(
    result: StoredResult, project: Project, before: StoredResult | None
) -> str:
    """Say what became of a result once a person had closed its thread.

    ``before`` was taken before the thread was opened again.
    """
    what = "Its result" if before is None else f"What came after run {before.counts_to}"
    taken = "Its result was taken." if result.taken else f"{what} was not taken."
    if project.repository is None:
        return f"{taken} {NO_REPOSITORY}"
    if not result.taken:
        return f"{taken} New threads do not start with it."
    goes_nowhere = not moves_start(project) and server_for_requests(project) is None
    if result.state == ResultState.NOT_ASKED and goes_nowhere:
        return f"{taken} {NOT_MOVED}"
    parts = [taken, WHAT_BECAME[result.state]]
    if result.request_to_merge is not None:
        parts.append(f"Its address is {result.request_to_merge.address}.")
    if result.state in (ResultState.REQUESTED, ResultState.PUSHED):
        parts.append(_ONCE_MERGED)
    return " ".join(parts)


def stayed_out_in_words(result: StoredResult) -> str:
    """Say why a taken result did not come into the start, where no agent tried."""
    parts = [WHAT_BECAME[result.state], why_in_words(result)]
    parts.append("The thread stays closed. A person can ask for it again on its page.")
    return " ".join(filter(None, parts))
