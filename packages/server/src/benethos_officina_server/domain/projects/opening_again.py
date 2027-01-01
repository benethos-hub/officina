"""Open a closed thread again, so that it takes further tasks.

No run begins with it, nothing is sent and no branch moves. What was taken stays where
it is. It counts for the runs that the thread had then. What a later run leaves has to
be taken anew.
"""

from __future__ import annotations

from benethos_officina_common.states import ResultReason, ResultState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.bringing_in import goes_somewhere
from benethos_officina_server.domain.projects.opening import known
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.results import ARRIVED, ON_THEIR_WAY, StoredResult


class ResultOnItsWayError(Exception):
    """Nobody calls back a result that is on its way. The text says so to a person."""


async def open_again(data: Transaction, project: Project, thread: Thread) -> Thread:
    """Open a closed thread of a locked project again and return it.

    Raise ``ResultOnItsWayError`` while something still happens with its result.
    """
    result = thread.result
    if result is not None and result.state in ON_THEIR_WAY:
        raise ResultOnItsWayError(
            "The result of the thread is on its way. Once that is settled, the thread"
            " can be opened again."
        )
    last = await data.runs.last_place(thread.id)
    # Without a run there is nothing that a result could count for.
    if result is not None and last > 0 and _has_arrived(project, result):
        await data.results.keep(thread.id, last)
    else:
        # Whoever takes the next result takes this work with it.
        await data.results.forget(thread.id)
    await data.threads.reopen(thread.id)
    return known(await data.threads.one(thread.id), thread.id)


def _has_arrived(project: Project, result: StoredResult) -> bool:
    """Say whether a result was taken and has nowhere to go any more."""
    if not result.taken:
        return False
    if result.state == ResultState.NOT_ASKED:
        # Where something follows from a result, this one was left on its branch.
        return not goes_somewhere(project)
    there = (*ARRIVED, ResultState.NOTHING)
    return result.state in there or result.reason == ResultReason.MADE_BEFORE
