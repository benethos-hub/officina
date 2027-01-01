"""Open a thread in a project, enter runs in it, close it and open it again."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Final
from uuid import UUID

from benethos_officina_common.states import (
    NoticeReason,
    ProjectAct,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.opening import (
    ConsoleError,
    NewTask,
    ProjectArchivedError,
    ShortTakenError,
    ThreadClosedError,
    UnknownThreadError,
    enter_run,
    known,
    open_thread,
    refuse_upkeep,
    release_line,
)
from benethos_officina_server.domain.projects.opening_again import (
    ResultOnItsWayError,
    open_again,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.projects.results import (
    ThreadAtWorkError,
    end_thread,
)
from benethos_officina_server.domain.runs.given_files import runs_with_files
from benethos_officina_server.domain.runs.line import (
    Effect,
    pass_on,
    pass_on_the_rest,
    tell_others,
)
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.files import StoredFile
from benethos_officina_server.shared.notices import (
    Notice,
)
from benethos_officina_server.shared.projects import Thread
from benethos_officina_server.shared.runs import RunOfThread

# The layers above take this from here and not from the data.
__all__ = [
    "ConsoleError",
    "Notice",
    "ResultOnItsWayError",
    "RunOfThread",
    "ShortTakenError",
    "Thread",
    "ThreadAtWorkError",
    "ProjectArchivedError",
    "ThreadClosedError",
    "Threads",
    "UnknownThreadError",
]

# A notice of these reasons tells that a run has ended.
_ENDS: Final = frozenset(
    {NoticeReason.FINISHED, NoticeReason.FAILED, NoticeReason.STOPPED}
)


class Threads:
    """What a person does with the threads of the projects.

    ``by`` is the user who does it.
    """

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def open(
        self,
        project_id: UUID,
        title: str,
        short: str | None,
        *,
        by: UUID,
    ) -> Thread:
        """Open a thread. Without a short form it gets one from its title.

        Raise ``UnknownProjectError`` when there is no such project, and what
        ``open_thread`` raises.
        """
        async with self._database.transaction() as data:
            # Two threads that are opened at once do not take the same short form.
            if await data.projects.lock(project_id) is None:
                raise UnknownProjectError(str(project_id))
            thread = await open_thread(data, project_id, title, short, by_id=by)
        self._tell(thread)
        return thread

    async def of_project(self, project_id: UUID) -> list[Thread]:
        """Return the threads of a project, the newest first.

        The one for its upkeep is not among them.
        """
        async with self._database.transaction() as data:
            if await data.projects.one(project_id) is None:
                raise UnknownProjectError(str(project_id))
            threads = await data.threads.of_project(project_id)
            return [one for one in threads if one.kind != ThreadKind.UPKEEP]

    async def one(self, thread_id: UUID) -> Thread:
        """Return one thread or raise ``UnknownThreadError``."""
        async with self._database.transaction() as data:
            return known(await data.threads.one(thread_id), thread_id)

    async def runs(self, thread_id: UUID) -> list[RunOfThread]:
        """Return the runs of a thread with their answers, in the order of its line."""
        async with self._database.transaction() as data:
            known(await data.threads.one(thread_id), thread_id)
            return await runs_in(data, thread_id)

    async def enter(
        self,
        thread_id: UUID,
        task: str,
        kind: str | None = None,
        *,
        go_on: bool = False,
        files: Sequence[UUID] = (),
        by: UUID,
    ) -> UUID:
        """Enter a run at the end of the line and return its id.

        It begins at once when no other run of the thread works, nothing holds the
        line and the project has room for one more thread at work.
        With ``go_on`` a line that is held goes on first. The runs that wait in
        it still come before the new one. The console always goes on with a text of
        a person.

        ``files`` are the ids of those that go along with the task. They become
        attachments of the project. Raise what ``enter_run`` raises.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            # A person who writes to the console wants an answer.
            go_on = go_on or thread.kind == ThreadKind.CONSOLE
            new = NewTask(task, by_id=by, kind=kind, go_on=go_on, files=tuple(files))
            run_id, begun = await enter_run(data, self._catalog, thread, new)
        effect = Effect(run_changed=True, others=begun)
        await pass_on(effect, run_id, self._tasks, self._live)
        if thread.held and go_on:
            self._tell(thread)
        if files:
            self._live.put(Change("project", project_id=thread.project_id))
        return run_id

    async def go_on(self, thread_id: UUID) -> Thread:
        """Let a line go on that a run holds which failed or was stopped.

        A line that nothing holds stays as it is. Nothing keeps who does it.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            begun = await release_line(data, thread)
            thread = known(await data.threads.one(thread_id), thread_id)
        await tell_others(begun, self._tasks, self._live)
        self._tell(thread)
        return thread

    async def close(
        self, thread_id: UUID, *, take_result: bool = False, by: UUID
    ) -> Thread:
        """Close a thread. The runs that wait in it still have their turn.

        With ``take_result`` its result is confirmed. A thread that is closed already
        stays as it is. Raise ``ThreadAtWorkError`` when a run could still change the
        result, ``ProjectArchivedError`` when the result is to be taken in an archived
        project, and ``ConsoleError`` for the console. A project always has one.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            if thread.kind == ThreadKind.CONSOLE:
                raise ConsoleError("The console of a project stays open.")
            refuse_upkeep(thread)
            project = await data.projects.one(thread.project_id)
            if project is None:
                raise UnknownProjectError(str(thread.project_id))
            if take_result and project.archived_at is not None:
                raise ProjectArchivedError(str(project.id))
            effect = await end_thread(
                data, self._catalog, project, thread, take_result=take_result, by=by
            )
            thread = known(await data.threads.one(thread_id), thread_id)
        self._tell(thread)
        await pass_on_the_rest(effect, self._tasks, self._live)
        return thread

    async def open_again(self, thread_id: UUID, *, by: UUID) -> Thread:
        """Open a closed thread again, so that it takes further tasks.

        What was taken stays taken, and what comes now has to be taken anew. A thread
        that is open stays as it is. Raise ``ResultOnItsWayError`` while its result is
        on its way, ``ProjectArchivedError``, and ``ConsoleError`` for the upkeep.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            refuse_upkeep(thread)
            project = await data.projects.one(thread.project_id)
            if project is None:
                raise UnknownProjectError(str(thread.project_id))
            if project.archived_at is not None:
                raise ProjectArchivedError(str(project.id))
            if thread.state == ThreadState.CLOSED:
                thread = await open_again(data, project, thread)
                act = ProjectAct.THREAD_OPENED_AGAIN
                await data.project_steps.add(project.id, act, by, thread.title)
        self._tell(thread)
        return thread

    def _tell(self, thread: Thread) -> None:
        change = Change("thread", thread_id=thread.id, project_id=thread.project_id)
        self._live.put(change)


async def runs_in(data: Transaction, thread_id: UUID) -> list[RunOfThread]:
    """Return the runs of a thread with all that a person reads of them there."""
    told: dict[UUID | None, list[Notice]] = {}
    for one in await _notices(data, thread_id):
        told.setdefault(one.run_id, []).append(one)
    saved = await data.files.of_threads(thread_id)
    return [
        replace(
            run,
            notices=tuple(told.get(run.id, ())),
            files=tuple(file for file in saved if file.run_id == run.id),
        )
        for run in await runs_with_files(data, thread_id)
    ]


async def _notices(data: Transaction, console_id: UUID) -> list[Notice]:
    """Return what the server told a console, with the files that came with each end.

    They are what the thread saved since the end before. A run that another one follows
    in the line ends without a notice, so its files come with the next one.
    """
    notices = await data.notices.of_console(console_id)
    ended = {one.thread_id for one in notices if one.reason in _ENDS}
    if not ended:
        return notices
    saved = await data.files.of_threads(*ended)
    # The place of the last run in each thread whose end was told.
    last: dict[UUID, int] = {}
    told = []
    for one in notices:
        files: tuple[StoredFile, ...] = ()
        if one.reason in _ENDS:
            places = range(last.get(one.thread_id, 0) + 1, one.place + 1)
            last[one.thread_id] = one.place
            of_thread = (file for file in saved if file.thread_id == one.thread_id)
            files = tuple(file for file in of_thread if file.place in places)
        told.append(replace(one, files=files))
    return told


async def _locked(data: Transaction, thread_id: UUID) -> Thread:
    return known(await data.threads.lock(thread_id), thread_id)
