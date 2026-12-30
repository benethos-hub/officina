"""Open a thread in a project, enter runs in it and close it."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from agent_xt_common.states import ThreadKind
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.projects.opening import (
    ConsoleError,
    NewTask,
    ProjectArchivedError,
    ShortTakenError,
    ThreadClosedError,
    UnknownThreadError,
    enter_run,
    known,
    open_thread,
    release_line,
)
from agent_xt_server.domain.projects.projects import UnknownProjectError
from agent_xt_server.domain.projects.results import (
    ThreadAtWorkError,
    end_thread,
    tell_settled,
)
from agent_xt_server.domain.runs.line import Effect, pass_on, tell_others
from agent_xt_server.domain.runs.live import Change, Live
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.shared.records import (
    Notice,
    RunOfThread,
    StoredFile,
    Thread,
)

# The layers above take this from here and not from the data.
__all__ = [
    "ConsoleError",
    "Notice",
    "RunOfThread",
    "ShortTakenError",
    "Thread",
    "ThreadAtWorkError",
    "ProjectArchivedError",
    "ThreadClosedError",
    "Threads",
    "UnknownThreadError",
]


class Threads:
    """What a person does with the threads of the projects."""

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def open(self, project_id: UUID, title: str, short: str | None) -> Thread:
        """Open a thread. Without a short form it gets one from its title.

        Raise ``UnknownProjectError`` when there is no such project, and what
        ``open_thread`` raises.
        """
        async with self._database.transaction() as data:
            # Two threads that are opened at once do not take the same short form.
            if await data.projects.lock(project_id) is None:
                raise UnknownProjectError(str(project_id))
            thread = await open_thread(data, project_id, title, short)
        self._tell(thread)
        return thread

    async def of_project(self, project_id: UUID) -> list[Thread]:
        """Return the threads of a project, the newest first."""
        async with self._database.transaction() as data:
            if await data.projects.one(project_id) is None:
                raise UnknownProjectError(str(project_id))
            return await data.threads.of_project(project_id)

    async def one(self, thread_id: UUID) -> Thread:
        """Return one thread or raise ``UnknownThreadError``."""
        async with self._database.transaction() as data:
            return known(await data.threads.one(thread_id), thread_id)

    async def runs(self, thread_id: UUID) -> list[RunOfThread]:
        """Return the runs of a thread with their answers, in the order of its line."""
        async with self._database.transaction() as data:
            known(await data.threads.one(thread_id), thread_id)
            told: dict[UUID, list[Notice]] = {}
            for one in await data.notices.of_console(thread_id):
                told.setdefault(one.run_id, []).append(one)
            saved: dict[UUID | None, list[StoredFile]] = {}
            for file in await data.files.of_thread(thread_id):
                saved.setdefault(file.run_id, []).append(file)
            return [
                replace(
                    run,
                    notices=tuple(told.get(run.id, ())),
                    files=tuple(saved.get(run.id, ())),
                )
                for run in await data.runs.read_in_thread(thread_id)
            ]

    async def enter(
        self,
        thread_id: UUID,
        task: str,
        kind: str | None = None,
        *,
        go_on: bool = False,
    ) -> UUID:
        """Enter a run at the end of the line and return its id.

        It begins at once when no other run of the thread works, nothing holds the
        line and the project has room for one more thread at work.
        With ``go_on`` a line that is held goes on first. The runs that wait in
        it still come before the new one. The console always goes on with a text of
        a person.

        Raise what ``enter_run`` raises.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            # A person who writes to the console wants an answer.
            go_on = go_on or thread.kind == ThreadKind.CONSOLE
            new = NewTask(task, kind=kind, go_on=go_on)
            run_id, begun = await enter_run(data, self._catalog, thread, new)
        effect = Effect(run_changed=True, others=begun)
        await pass_on(effect, run_id, self._tasks, self._live)
        if thread.held and go_on:
            self._tell(thread)
        return run_id

    async def go_on(self, thread_id: UUID) -> Thread:
        """Let a line go on that a run holds which failed or was stopped.

        A line that nothing holds stays as it is.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            begun = await release_line(data, thread)
            thread = known(await data.threads.one(thread_id), thread_id)
        await tell_others(begun, self._tasks, self._live)
        self._tell(thread)
        return thread

    async def close(self, thread_id: UUID, *, take_result: bool = False) -> Thread:
        """Close a thread. The runs that wait in it still have their turn.

        With ``take_result`` its result is confirmed. A thread that is closed already
        stays as it is. Raise ``ThreadAtWorkError`` when a run could still change the
        result, and ``ConsoleError`` for the console. A project always has one.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            if thread.kind == ThreadKind.CONSOLE:
                raise ConsoleError("The console of a project stays open.")
            project = await data.projects.one(thread.project_id)
            if project is None:
                raise UnknownProjectError(str(thread.project_id))
            handed_out = await end_thread(
                data, project, thread, take_result=take_result
            )
            thread = known(await data.threads.one(thread_id), thread_id)
        if handed_out.task_added:
            self._tasks.wake()
        self._tell(thread)
        tell_settled(self._live, thread.project_id, handed_out)
        return thread

    def _tell(self, thread: Thread) -> None:
        change = Change("thread", thread_id=thread.id, project_id=thread.project_id)
        self._live.put(change)


async def _locked(data: Transaction, thread_id: UUID) -> Thread:
    return known(await data.threads.lock(thread_id), thread_id)
