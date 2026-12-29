"""Open a thread in a project, enter runs in it and close it."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from uuid import UUID, uuid4

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.states import RunState, ThreadKind, ThreadState
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.projects.console import coordinator_of
from agent_xt_server.domain.projects.projects import UnknownProjectError
from agent_xt_server.domain.runs.line import ENDS, Effect, begin_next, pass_on
from agent_xt_server.domain.runs.live import Change, Live
from agent_xt_server.domain.runs.runs import add_run, first_agent, first_type
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.shared.records import (
    NewRun,
    NewThread,
    Notice,
    RunOfThread,
    Thread,
)

# The most characters of a short form that is made from a title.
_SHORT = 40

# The layers above take this from here and not from the data.
__all__ = [
    "ConsoleError",
    "Notice",
    "RunOfThread",
    "ShortTakenError",
    "Thread",
    "ThreadClosedError",
    "Threads",
    "UnknownThreadError",
]


class UnknownThreadError(Exception):
    """There is no thread with this id."""


class ShortTakenError(Exception):
    """Another thread of the project has this short form."""


class ThreadClosedError(Exception):
    """A closed thread takes no run."""


class ConsoleError(Exception):
    """The console of a project does not take this. The text says why."""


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

        Raise ``UnknownProjectError`` when there is no such project, and
        ``ShortTakenError`` when the short form is not free.
        """
        async with self._database.transaction() as data:
            # Two threads that are opened at once do not take the same short form.
            if await data.projects.lock(project_id) is None:
                raise UnknownProjectError(str(project_id))
            taken = {one.short for one in await data.threads.of_project(project_id)}
            if short in taken:
                raise ShortTakenError(short)
            new = NewThread(
                id=uuid4(),
                project_id=project_id,
                title=title,
                short=short or _short_form(title, taken),
            )
            await data.threads.add(new)
            thread = _known(await data.threads.one(new.id), new.id)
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
            return _known(await data.threads.one(thread_id), thread_id)

    async def runs(self, thread_id: UUID) -> list[RunOfThread]:
        """Return the runs of a thread with their answers, in the order of its line."""
        async with self._database.transaction() as data:
            _known(await data.threads.one(thread_id), thread_id)
            told: dict[UUID, list[Notice]] = {}
            for one in await data.notices.of_console(thread_id):
                told.setdefault(one.run_id, []).append(one)
            found = await data.runs.read_in_thread(thread_id)
            return [replace(run, notices=tuple(told.get(run.id, ()))) for run in found]

    async def enter(
        self,
        thread_id: UUID,
        task: str,
        kind: str | None = None,
        *,
        go_on: bool = False,
    ) -> UUID:
        """Enter a run at the end of the line and return its id.

        It begins at once when no other run works and nothing holds the line.
        With ``go_on`` a line that is held goes on first. The runs that wait in
        it still come before the new one. The console always goes on with a text of
        a person.

        Raise ``ThreadClosedError`` when the thread is closed, ``ConsoleError`` when
        a type is named for a run of the console, and what ``first_type`` and
        ``first_agent`` raise.
        """
        run_id = uuid4()
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            root = first_agent(
                self._catalog, run_id, task, await self._type(data, thread, kind)
            )
            if thread.state == ThreadState.CLOSED:
                raise ThreadClosedError(str(thread_id))
            is_console = thread.kind == ThreadKind.CONSOLE
            released = thread.held and (go_on or is_console)
            next_run = await _release(data, thread_id) if released else None
            before = await data.runs.of_thread(thread_id)
            held = thread.held and not released
            waits = held or any(one.state not in ENDS for one in before)
            run = NewRun(
                id=run_id,
                task=task,
                state=RunState.WAITING if waits else RunState.OPENED,
                thread_id=thread_id,
                place=len(before) + 1,
            )
            await add_run(data, run, root)
        effect = Effect(run_changed=True, task_added=not waits, next_run=next_run)
        await pass_on(effect, run_id, self._tasks, self._live)
        if released:
            self._tell(thread)
        return run_id

    async def go_on(self, thread_id: UUID) -> Thread:
        """Let a line go on that a run holds which failed or was stopped.

        A line that nothing holds stays as it is.
        """
        next_run = None
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            if thread.held:
                next_run = await _release(data, thread_id)
            thread = _known(await data.threads.one(thread_id), thread_id)
        if next_run is not None:
            effect = Effect(run_changed=True, task_added=True)
            await pass_on(effect, next_run, self._tasks, self._live)
        self._tell(thread)
        return thread

    async def close(self, thread_id: UUID) -> Thread:
        """Close a thread. The runs that wait in it still have their turn.

        Raise ``ConsoleError`` for the console. A project always has one.
        """
        async with self._database.transaction() as data:
            thread = await _locked(data, thread_id)
            if thread.kind == ThreadKind.CONSOLE:
                raise ConsoleError("The console of a project stays open.")
            await data.threads.close(thread_id)
            thread = _known(await data.threads.one(thread_id), thread_id)
        self._tell(thread)
        return thread

    async def _type(
        self, data: Transaction, thread: Thread, name: str | None
    ) -> AgentType:
        """Return the type of the first agent of a run in a thread."""
        project = await data.projects.one(thread.project_id)
        if thread.kind == ThreadKind.WORK or project is None:
            return first_type(self._catalog, name, project)
        if name is not None:
            raise ConsoleError("The project names the agent of its console.")
        return coordinator_of(self._catalog, project)

    def _tell(self, thread: Thread) -> None:
        change = Change("thread", thread_id=thread.id, project_id=thread.project_id)
        self._live.put(change)


async def _locked(data: Transaction, thread_id: UUID) -> Thread:
    return _known(await data.threads.lock(thread_id), thread_id)


async def _release(data: Transaction, thread_id: UUID) -> UUID | None:
    """Let a line that is held go on. Return the run that begins."""
    await data.threads.release(thread_id)
    return await begin_next(data, thread_id)


def _known(thread: Thread | None, thread_id: UUID) -> Thread:
    if thread is None:
        raise UnknownThreadError(str(thread_id))
    return thread


def _short_form(title: str, taken: set[str]) -> str:
    """Make a plain name from a title that no other thread has."""
    # An accent becomes a sign of its own here, and the letter stays.
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    words = re.sub(r"[^a-z0-9]+", "-", plain.lower())
    short = words.strip("-")[:_SHORT].strip("-") or "thread"
    if short not in taken:
        return short
    number = 2
    while f"{short}-{number}" in taken:
        number += 1
    return f"{short}-{number}"
