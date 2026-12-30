"""Bring the confirmed result of a thread into the branch that threads start from.

A worker moves the branch. A project hands out one result at a time, so that two
threads that are closed at once come one after the other.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from agent_xt_common.messaging.turns import BroughtIn, Noted
from agent_xt_common.states import (
    ResultState,
    RunState,
    ThreadKind,
    ThreadState,
)
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.projects.opening import (
    ConsoleError,
    ProjectArchivedError,
    known,
)
from agent_xt_server.domain.runs.live import Change, Live
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.shared.records import Project, Run, Thread


class ThreadAtWorkError(Exception):
    """A run of the thread works or waits, so its result is not final."""


class StartStaysError(Exception):
    """The project does not move the branch that its threads start from."""


@dataclass(frozen=True)
class HandedOut:
    """What the next result of a project led to."""

    # A task for a worker is stored.
    task_added: bool = False
    # The threads that turned out to have left nothing.
    settled: tuple[UUID, ...] = ()


def moves_start(project: Project) -> bool:
    """Say whether a confirmed result moves the branch that threads start from.

    With a remote they start at the branch there, and nothing is pushed to it.
    """
    return (
        project.repository is not None
        and project.remote is None
        and (project.moves_start)
    )


async def end_thread(
    data: Transaction, project: Project, thread: Thread, *, take_result: bool
) -> HandedOut:
    """Close a thread and say what becomes of its result. The project is locked.

    Raise ``ThreadAtWorkError`` when the result is to be taken and is not final.
    """
    if thread.state == ThreadState.CLOSED:
        return HandedOut()
    if take_result:
        await _refuse_at_work(data, thread)
    await data.threads.close(thread.id)
    if not take_result or not moves_start(project):
        await data.threads.ask_result(thread.id, ResultState.NOT_ASKED)
        return HandedOut()
    await data.threads.ask_result(thread.id, ResultState.WAITING)
    return await hand_out(data, project.id)


async def _refuse_at_work(data: Transaction, thread: Thread) -> None:
    unfinished = await data.runs.unfinished(thread.project_id)
    if any(one.thread_id == thread.id for one in unfinished):
        raise ThreadAtWorkError(thread.short)


async def hand_out(data: Transaction, project_id: UUID) -> HandedOut:
    """Store a task for the result that waits longest. The project is locked.

    There is none while another one is out. A thread whose copies are not closed yet
    can still bring its work, so it is passed over until then.
    """
    waiting: list[tuple[datetime, Thread]] = [
        (one.result.asked_at, one)
        for one in await data.threads.of_project(project_id)
        if one.result is not None and one.result.state == ResultState.WAITING
    ]
    if not waiting or await data.tasks.unended(project_id, "bring_in"):
        return HandedOut()
    closing = {one.run_id for one in await data.tasks.unended(project_id, "close_copy")}
    settled: list[UUID] = []
    for _, thread in sorted(waiting, key=lambda one: one[0]):
        line = await data.runs.of_thread(thread.id)
        if any(run.id in closing for run in line):
            continue
        run = _with_result(line)
        if run is None or run.commit is None:
            await data.threads.end_result(thread.id, ResultState.NOTHING)
            settled.append(thread.id)
            continue
        await data.threads.set_result_commit(thread.id, run.commit)
        root, *_ = await data.agents.of_run(run.id)
        await data.tasks.add(uuid4(), root.id, "bring_in")
        return HandedOut(True, tuple(settled))
    return HandedOut(False, tuple(settled))


def _with_result(line: list[Run]) -> Run | None:
    """Return the last run that finished and left work."""
    left = [
        one for one in line if one.state == RunState.FINISHED and one.commit is not None
    ]
    return left[-1] if left else None


def tell_settled(live: Live, project_id: UUID, handed_out: HandedOut) -> None:
    for thread_id in handed_out.settled:
        live.put(Change("thread", thread_id=thread_id, project_id=project_id))


class Results:
    """Takes in what a worker did with a result, and lets a person ask again."""

    def __init__(self, database: Database, live: Live, tasks: Tasks) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks

    async def ask_again(self, thread_id: UUID) -> Thread:
        """Bring the result of a closed thread in, also when that failed before.

        A result that waits or is brought in stays as it is. Raise
        ``UnknownThreadError``, ``ConsoleError``, ``ThreadAtWorkError``,
        ``StartStaysError`` or ``ProjectArchivedError``.
        """
        async with self._database.transaction() as data:
            thread = known(await data.threads.lock(thread_id), thread_id)
            project = await data.projects.one(thread.project_id)
            if thread.kind == ThreadKind.CONSOLE or project is None:
                raise ConsoleError("The console of a project has no result.")
            if project.archived_at is not None:
                raise ProjectArchivedError(str(project.id))
            if not moves_start(project):
                raise StartStaysError(project.name)
            handed_out = HandedOut()
            if thread.result is None or thread.result.state not in _DONE:
                if thread.state == ThreadState.OPEN:
                    raise ThreadAtWorkError(thread.short)
                await _refuse_at_work(data, thread)
                await data.threads.ask_result(thread_id, ResultState.WAITING)
                handed_out = await hand_out(data, project.id)
            thread = known(await data.threads.one(thread_id), thread_id)
        self._pass_on(thread, handed_out)
        return thread

    async def brought_in(self, request: BroughtIn) -> Noted:
        """Store what became of a result and hand out the next. Twice does no harm."""
        async with self._database.transaction() as data:
            task = await data.tasks.one(request.task)
            if task is None or task.kind != "bring_in":
                return Noted()
            run = await data.runs.lock(task.run_id)
            # Another answer can have been faster.
            task = await data.tasks.one(request.task)
            if run is None or run.thread_id is None or task is None or task.ended:
                return Noted()
            await data.tasks.end_one(task.id)
            await data.threads.end_result(
                run.thread_id,
                ResultState(request.state),
                request.branch,
            )
            thread = known(await data.threads.one(run.thread_id), run.thread_id)
            handed_out = await hand_out(data, thread.project_id)
        self._pass_on(thread, handed_out)
        return Noted()

    def _pass_on(self, thread: Thread, handed_out: HandedOut) -> None:
        if handed_out.task_added:
            self._tasks.wake()
        self._live.put(
            Change("thread", thread_id=thread.id, project_id=thread.project_id)
        )
        tell_settled(self._live, thread.project_id, handed_out)


_DONE = (ResultState.WAITING, ResultState.BROUGHT_IN)
