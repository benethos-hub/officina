"""Read the threads of a project page by page, with how each one stands."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from agent_xt_common.states import RunState, ThreadStanding, ThreadState
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.projects.opening import UnknownThreadError
from agent_xt_server.domain.projects.projects import UnknownProjectError
from agent_xt_server.shared.records import ListedThread, ThreadCounts, WantedThreads

# The layers above take this from here and not from the data.
__all__ = ["Lists", "ListedThread", "ThreadPage", "WantedThreads", "standing_of"]


@dataclass(frozen=True, kw_only=True)
class ThreadPage:
    """Some of the threads of a project."""

    threads: list[ListedThread]
    # Whether others follow that were opened earlier.
    older: bool
    counts: ThreadCounts


class Lists:
    """What a person reads in the lists."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def threads(
        self,
        project_id: UUID,
        wanted: WantedThreads,
        *,
        after: UUID | None = None,
        most: int = 20,
    ) -> ThreadPage:
        """Return at most so many threads for work, the one opened last first.

        ``after`` is the last thread that the reader has. Raise
        ``UnknownProjectError``, or ``UnknownThreadError`` when that thread does not
        belong to the project.
        """
        async with self._database.transaction() as data:
            if await data.projects.one(project_id) is None:
                raise UnknownProjectError(str(project_id))
            last = None if after is None else await data.threads.one(after)
            if after is not None and (last is None or last.project_id != project_id):
                raise UnknownThreadError(str(after))
            # One more than asked for says whether others follow.
            found = await data.thread_lists.page(project_id, wanted, last, most + 1)
            counts = await data.thread_lists.counts(project_id, wanted)
        return ThreadPage(threads=found[:most], older=len(found) > most, counts=counts)


def standing_of(one: ListedThread) -> ThreadStanding:
    """Say how a thread stands. What needs a person comes first."""
    if one.questions or one.commands:
        return ThreadStanding.ASKS
    if one.thread.held:
        return ThreadStanding.HELD
    if one.at_work:
        return ThreadStanding.WORKING
    if one.thread.state == ThreadState.CLOSED:
        return ThreadStanding.CLOSED
    if one.last_state is None:
        return ThreadStanding.NEW
    return _ENDS[one.last_state]


_ENDS = {
    RunState.FINISHED: ThreadStanding.FINISHED,
    RunState.FAILED: ThreadStanding.FAILED,
    RunState.STOPPED: ThreadStanding.STOPPED,
}
