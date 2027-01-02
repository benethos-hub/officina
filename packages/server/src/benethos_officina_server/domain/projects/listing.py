"""Read the projects, and the threads of one in pages, with how each stands."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.states import (
    ProjectFilter,
    RunState,
    ThreadStanding,
    ThreadState,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.opening import UnknownThreadError
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.shared.chats import ChatHit
from benethos_officina_server.shared.project_steps import ProjectStep
from benethos_officina_server.shared.projects import (
    ListedProject,
    ListedThread,
    Project,
    ThreadCounts,
    ThreadHit,
    WantedProjects,
    WantedThreads,
)

# The layers above take this from here and not from the data.
__all__ = [
    "Found",
    "ListedProject",
    "ListedThread",
    "Lists",
    "ProjectList",
    "ProjectStepPage",
    "ThreadPage",
    "WantedProjects",
    "WantedThreads",
    "standing_of",
    "standing_of_project",
]


@dataclass(frozen=True, kw_only=True)
class ProjectList:
    """The projects that fit."""

    projects: list[ListedProject]
    by_state: Mapping[str, int]


@dataclass(frozen=True, kw_only=True)
class ThreadPage:
    """Some of the threads of a project."""

    threads: list[ListedThread]
    # Whether others follow that were opened earlier.
    older: bool
    counts: ThreadCounts


@dataclass(frozen=True, kw_only=True)
class ProjectStepPage:
    """Some of what persons did with a project."""

    steps: list[ProjectStep]
    # Whether older ones follow, and how many there are in all.
    older: bool
    total: int


@dataclass(frozen=True, kw_only=True)
class Found:
    """What a search found, with whether each group leaves out others."""

    projects: list[Project]
    more_projects: bool
    threads: list[ThreadHit]
    more_threads: bool
    chats: list[ChatHit]
    more_chats: bool


class Lists:
    """What a person reads in the lists."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def projects(self, wanted: WantedProjects, *, by: UUID) -> ProjectList:
        """Return the wanted projects that a user reads, in the order of the names."""
        async with self._database.transaction() as data:
            return ProjectList(
                projects=await data.project_lists.every(wanted, by=by),
                by_state=await data.project_lists.counts(wanted.text, by=by),
            )

    async def threads(
        self,
        project_id: UUID,
        wanted: WantedThreads,
        *,
        after: UUID | None = None,
        most: int = 20,
        by: UUID,
    ) -> ThreadPage:
        """Return at most so many threads for work, the one opened last first.

        ``after`` is the last thread that the reader has. To a user who does not decide
        on what waits in the project, no thread of it is one that waits. Raise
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
            listed = data.thread_lists
            found = await listed.page(project_id, wanted, last, most + 1, by=by)
            counts = await listed.counts(project_id, wanted, by=by)
        return ThreadPage(threads=found[:most], older=len(found) > most, counts=counts)

    async def steps(
        self, project_id: UUID, *, after: int | None = None, most: int = 20
    ) -> ProjectStepPage:
        """Return what persons did with a project itself, the newest first.

        ``after`` is the number of the last step that the reader has. Raise
        ``UnknownProjectError``.
        """
        async with self._database.transaction() as data:
            if await data.projects.one(project_id) is None:
                raise UnknownProjectError(str(project_id))
            found = await data.project_steps.some(project_id, after, most + 1)
            total = await data.project_steps.count(project_id)
        return ProjectStepPage(steps=found[:most], older=len(found) > most, total=total)

    async def search(self, text: str, most: int = 10, *, by: UUID) -> Found:
        """Return what holds a text, at most so many of each kind.

        A project holds it in its name or its description, a thread and a chat in the
        title. A chat that is private to another user than ``by`` is not found, nor
        anything of a project that ``by`` does not read.
        Without a text there is nothing to find.
        """
        projects: list[Project] = []
        threads: list[ThreadHit] = []
        chats: list[ChatHit] = []
        if text:
            async with self._database.transaction() as data:
                projects = await data.search.projects(text, most + 1, by)
                threads = await data.search.threads(text, most + 1, by)
                chats = await data.search.chats(text, most + 1, by)
        return Found(
            projects=projects[:most],
            more_projects=len(projects) > most,
            threads=threads[:most],
            more_threads=len(threads) > most,
            chats=chats[:most],
            more_chats=len(chats) > most,
        )


def standing_of_project(one: ListedProject) -> ProjectFilter:
    """Say how a project stands. What needs a person comes first."""
    if one.project.archived_at is not None:
        return ProjectFilter.ARCHIVED
    if one.threads_waiting or one.points_waiting:
        return ProjectFilter.NEEDS_PERSON
    return ProjectFilter.WORKING if one.runs_working else ProjectFilter.AT_REST


def standing_of(one: ListedThread) -> ThreadStanding:
    """Say how a thread stands. What needs a person comes first."""
    if one.questions_waiting or one.commands_waiting or one.pauses_waiting:
        return ThreadStanding.ASKS
    if one.thread.to_confirm:
        return ThreadStanding.TO_CONFIRM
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
