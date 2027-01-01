"""Leave out what a notice says that does not hold any more.

A notice can wait behind a run of the console, or for the next one. In the meantime
that run or a person may let the line of the thread go on, ask for its result again or
open the thread again. Then nothing follows from the notice any more.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from benethos_officina_common.states import (
    AgentState,
    NoticeReason,
    RunState,
    ThreadState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.runs.ending import return_what_waits
from benethos_officina_server.shared.notices import Notice
from benethos_officina_server.shared.projects import Thread
from benethos_officina_server.shared.results import ARRIVED, ON_THEIR_WAY
from benethos_officina_server.shared.runs import Run

_OF_A_HELD_LINE = frozenset({NoticeReason.FAILED, NoticeReason.STOPPED})
_OF_A_RESULT = frozenset({NoticeReason.STAYED_OUT, NoticeReason.NOT_REQUESTED})


async def still_true(
    data: Transaction, project_id: UUID, notices: Sequence[Notice]
) -> list[Notice]:
    """Return the notices without those that are past.

    The line of a thread is held no longer by the run that the notice tells of. The
    result that did not arrive is on its way again. Or a closed thread is open again.
    """
    threads = {one.id: one for one in await data.threads.of_project(project_id)}
    return [one for one in notices if not _is_past(one, threads[one.thread_id])]


def _is_past(notice: Notice, thread: Thread) -> bool:
    if notice.reason in _OF_A_HELD_LINE:
        return thread.held_by != notice.about
    if notice.reason in _OF_A_RESULT:
        # A thread without one has a next task.
        result = thread.result
        return result is None or result.state in (*ON_THEIR_WAY, *ARRIVED)
    return notice.reason == NoticeReason.CLOSED and thread.state == ThreadState.OPEN


async def end_without_news(data: Transaction, project_id: UUID, run: Run) -> bool:
    """End a run that waits when all its notices are past. Return whether it did.

    It ends as one that was taken out of the line, and its notices stay with it. One
    that has something to tell of the memory begins all the same.
    """
    notices = await data.notices.of_run(run.id)
    if not notices or await still_true(data, project_id, notices):
        return False
    if await data.points.news_for(project_id, run.id):
        return False
    root, *_ = await data.agents.of_run(run.id)
    root = replace(root, state=AgentState.STOPPED)
    await data.agents.change(root)
    await return_what_waits(data, root)
    await data.runs.set_state(run.id, RunState.STOPPED)
    return True
