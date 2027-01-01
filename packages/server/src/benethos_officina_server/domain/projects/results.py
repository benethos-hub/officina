"""Take or give up the result of a thread. One that stayed out is asked for or left.

What follows from it is in ``runs.results``. It happens inside the line of the thread.
"""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messaging.turns import BroughtIn, Noted
from benethos_officina_common.states import (
    ProjectAct,
    ResultState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.bringing_in import (
    goes_somewhere,
    server_for_requests,
)
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.opening import (
    ConsoleError,
    ProjectArchivedError,
    known,
    refuse_upkeep,
)
from benethos_officina_server.domain.runs.line import (
    Effect,
    pass_on_the_rest,
    thread_changed,
)
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.notices import tell_what_became
from benethos_officina_server.domain.runs.results import hand_out, take_in
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.results import ARRIVED, ON_THEIR_WAY


class ThreadAtWorkError(Exception):
    """A run of the thread works or waits, so its result is not final."""


class ThreadOpenError(Exception):
    """The thread is open and has no result yet."""


class StartStaysError(Exception):
    """Nothing follows from a confirmed result in the project."""


class ResultNotTakenError(Exception):
    """No request to merge comes from the result. The text says why to a person."""


class ResultNotWaitingError(Exception):
    """There is no result to leave on its branch. The text says so to a person."""


async def end_thread(
    data: Transaction,
    catalog: Catalog,
    project: Project,
    thread: Thread,
    *,
    take_result: bool,
    by: UUID | None = None,
) -> Effect:
    """Close a thread and say what becomes of its result. The project is locked.

    When it was opened again and no run came since, what was taken before counts again.
    ``by`` is the user, when a person closes it. Raise ``ThreadAtWorkError`` when the
    result is to be taken and is not final.
    """
    if thread.state == ThreadState.CLOSED:
        return Effect()
    if take_result:
        await _refuse_at_work(data, thread)
    await data.threads.close(thread.id, by)
    before, last = thread.taken_before, await data.runs.last_place(thread.id)
    if before is not None and before.counts_to == last:
        await data.results.count_again(thread.id, last)
        if not take_result or before.state in _DONE:
            return Effect(others=await tell_what_became(data, catalog, thread.id))
    if not take_result or not goes_somewhere(project):
        state = ResultState.NOT_ASKED
        confirmed_by = by if take_result else None
        await data.results.ask(thread.id, state, taken=take_result, by=confirmed_by)
        return Effect(others=await tell_what_became(data, catalog, thread.id))
    await data.results.ask(thread.id, ResultState.WAITING, by=by)
    return await hand_out(data, catalog, project.id)


async def _refuse_at_work(data: Transaction, thread: Thread) -> None:
    unfinished = await data.runs.unfinished(thread.project_id)
    if any(one.thread_id == thread.id for one in unfinished):
        raise ThreadAtWorkError(thread.short)


def _refuse_not_taken(project: Project, thread: Thread) -> None:
    """Refuse to make a request to merge for a result that nobody confirmed.

    It leaves the system. In a project that brings results in, asking for one here
    confirms it.
    """
    taken = thread.result is not None and thread.result.taken
    if server_for_requests(project) is not None and not taken:
        raise ResultNotTakenError(
            "The thread was closed without taking its result, so no request to merge is"
            " made for it. Its branch can be pushed by hand."
        )


def _taker(thread: Thread, by: UUID | None) -> UUID | None:
    """Return the user who confirmed a result, once ``by`` asks for it again.

    Asking confirms a result that nobody confirmed. The user of any other stays.
    """
    if thread.result is None or not thread.result.taken:
        return by
    user = thread.result.confirmed_by_user
    return None if user is None else user.id


class Results:
    """Takes in what a worker did with a result, and lets a person ask again."""

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def ask_again(self, thread_id: UUID, *, by: UUID) -> Thread:
        """Bring the result of a thread in, also when that failed before.

        In a project that names its Git server a request to merge is made instead. The
        thread is closed, or open again since its result stayed out. It is closed then.
        A result that is on its way, brought in or requested stays as it is. ``by`` is
        the user who asks. It becomes the one who confirmed the result only when nobody
        did before. Raise ``ResultNotTakenError`` when a request to merge would
        come from a result that nobody confirmed. Raise also ``UnknownThreadError``,
        ``ConsoleError``, ``ThreadOpenError``, ``ThreadAtWorkError``,
        ``StartStaysError`` or ``ProjectArchivedError``.
        """
        async with self._database.transaction() as data:
            thread = known(await data.threads.lock(thread_id), thread_id)
            project = await data.projects.one(thread.project_id)
            if thread.kind == ThreadKind.CONSOLE or project is None:
                raise ConsoleError("The console of a project has no result.")
            refuse_upkeep(thread)
            if project.archived_at is not None:
                raise ProjectArchivedError(str(project.id))
            if not goes_somewhere(project):
                raise StartStaysError(project.name)
            effect = Effect()
            if thread.result is None or thread.result.state not in _DONE:
                if thread.state == ThreadState.OPEN and thread.result is None:
                    raise ThreadOpenError(thread.short)
                await _refuse_at_work(data, thread)
                _refuse_not_taken(project, thread)
                if thread.state == ThreadState.OPEN:
                    await data.threads.close(thread_id, by)
                taker = _taker(thread, by)
                await data.results.ask(thread_id, ResultState.WAITING, by=taker)
                asked = ProjectAct.RESULT_ASKED_FOR
                await data.project_steps.add(project.id, asked, by, thread.title)
                effect = await hand_out(data, self._catalog, project.id)
            thread = known(await data.threads.one(thread_id), thread_id)
        effect = effect.with_other(thread_changed(thread))
        await pass_on_the_rest(effect, self._tasks, self._live)
        return thread

    async def leave(self, thread_id: UUID, *, by: UUID) -> Thread:
        """Leave a result that did not arrive on the branch of its thread.

        It stays taken, with the one who took it, and waits for nobody any more.
        ``ask_again`` can still send it. ``by`` is the user who leaves it there. Raise
        ``UnknownThreadError``, or ``ResultNotWaitingError`` when it does not wait.
        """
        async with self._database.transaction() as data:
            thread = known(await data.threads.lock(thread_id), thread_id)
            if not await data.waiting_results.did_not_arrive(thread_id):
                raise ResultNotWaitingError(
                    "The result of the thread does not wait for a person. Somebody may"
                    " have asked for it again."
                )
            await data.results.set_state(thread_id, ResultState.NOT_ASKED)
            left = ProjectAct.RESULT_LEFT
            await data.project_steps.add(thread.project_id, left, by, thread.title)
            thread = known(await data.threads.one(thread_id), thread_id)
        await pass_on_the_rest(thread_changed(thread), self._tasks, self._live)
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
            if run is None or task is None or task.ended:
                return Noted()
            await data.tasks.end_one(task.id)
            thread = known(await data.threads.one(run.thread_id), run.thread_id)
            effect = await take_in(data, self._catalog, thread, run, request)
        await pass_on_the_rest(effect, self._tasks, self._live)
        return Noted()


_DONE = (*ON_THEIR_WAY, *ARRIVED)
