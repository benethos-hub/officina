"""Leave out what a notice says of a held line that goes on by now.

A notice can wait behind a run of the console. That run, or a person, may let the line
of the thread go on in the meantime. Then nothing follows from the notice any more.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from benethos_officina_common.states import AgentState, NoticeReason, RunState
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.runs.ending import return_what_waits
from benethos_officina_server.shared.notices import Notice
from benethos_officina_server.shared.records import Run

_OF_A_HELD_LINE = frozenset({NoticeReason.FAILED, NoticeReason.STOPPED})


async def still_true(
    data: Transaction, project_id: UUID, notices: Sequence[Notice]
) -> list[Notice]:
    """Return the notices without those of a line that their run holds no longer."""
    threads = await data.threads.of_project(project_id)
    held_by = {one.id: one.held_by for one in threads}
    return [
        one
        for one in notices
        if one.reason not in _OF_A_HELD_LINE or held_by[one.thread_id] == one.about
    ]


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
