"""Tell the console of a project that a thread came to rest or asks something.

A notice becomes a run of the coordinator. Notices that wait together become one. Of a
thread in which persons work without the coordinator the next run takes it along.
All of it happens in the transaction that stores the reason for a notice, so none
is lost and none comes twice.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from uuid import UUID, uuid4

from benethos_officina_common.messaging.console import Mode
from benethos_officina_common.messaging.events import AgentFailed, AgentFinished
from benethos_officina_common.states import (
    Author,
    NoticeReason,
    ResultState,
    RunState,
    ThreadKind,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.first_agents import (
    UnknownTypeError,
    add_run,
    coordinator_of,
    first_agent,
)
from benethos_officina_server.domain.runs.line import begin_waiting
from benethos_officina_server.domain.runs.results_in_words import (
    decided_in_words,
    stayed_out_in_words,
)
from benethos_officina_server.domain.texts import CUT, shortened
from benethos_officina_server.shared.notices import (
    NewNotice,
)
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.runs import NewRun, Run

# How much of an answer or a question a notice holds.
MAX_NOTICE = 4_000
# The same for one that waits for the next run of the console. There is nothing to do in
# its thread, and the coordinator can read the whole there.
MAX_WAITING_NOTICE = 500

# The task of a run that notices begin. The notices come with its briefing.
_TASK = (
    "The server tells you something about threads of the project. Take note of it and"
    " do what follows from it."
)
_REASONS = {
    RunState.FINISHED: NoticeReason.FINISHED,
    RunState.FAILED: NoticeReason.FAILED,
    RunState.STOPPED: NoticeReason.STOPPED,
}

# A taken result is not in the start, and no agent tried to bring both together. When
# agents tried, ``tell_of_result`` tells of it.
_STAYED_OUT = (ResultState.BESIDE, ResultState.IN_USE, ResultState.FAILED)

_log = logging.getLogger(__name__)


async def tell_of_rest(
    data: Transaction, catalog: Catalog, run: Run, state: RunState
) -> tuple[UUID, ...]:
    """Enter a notice when the end of a run brought its thread to rest.

    A thread rests when its line is empty or held. Return the runs of the console
    that are new, begin now or got the notice.
    """
    thread = await data.threads.one(run.thread_id)
    if thread is None:
        return ()
    if not await is_at_rest(data, thread):
        return ()
    text = await last_words(data, run.id)
    return await _enter(data, catalog, thread, run, _REASONS[state], text)


async def is_at_rest(data: Transaction, thread: Thread) -> bool:
    """Say whether the line of a thread is empty or held."""
    unfinished = await data.runs.unfinished(thread.project_id)
    return thread.held or all(one.thread_id != thread.id for one in unfinished)


async def tell_of_result(
    data: Transaction,
    catalog: Catalog,
    thread: Thread,
    run: Run,
    why: str,
    reason: NoticeReason = NoticeReason.STAYED_OUT,
) -> tuple[UUID, ...]:
    """Enter a notice that a result stayed out after a run. Return the same.

    ``reason`` says when there is no request to merge for it instead.
    """
    return await _enter(data, catalog, thread, run, reason, why)


async def tell_what_became(
    data: Transaction, catalog: Catalog, thread_id: UUID
) -> tuple[UUID, ...]:
    """Enter a notice once it is settled what became of the result of a thread.

    The coordinator goes on from there. It hears of a taken result that stayed out, and
    of a thread of its own that a person closed. Of any other closed thread the list of
    the threads tells it. Return the same as ``tell_of_rest``.
    """
    thread = await data.threads.one(thread_id)
    project = None if thread is None else await data.projects.one(thread.project_id)
    if thread is None or project is None or thread.result is None:
        return ()
    line = await data.runs.of_thread(thread.id)
    if not line:
        return ()
    if thread.result.state in _STAYED_OUT:
        text = stayed_out_in_words(thread.result)
        return await _enter(
            data, catalog, thread, line[-1], NoticeReason.STAYED_OUT, text
        )
    if thread.closed_by_user is None or not is_of_coordinator(thread, line):
        return ()
    text = decided_in_words(thread.result, project, thread.taken_before)
    return await _enter(data, catalog, thread, line[-1], NoticeReason.CLOSED, text)


def is_of_coordinator(thread: Thread, line: Sequence[Run]) -> bool:
    """Say whether the coordinator has to do with a thread.

    It opened the thread, entered a task in it or checked its result.
    """
    return (
        thread.opened_by == Author.COORDINATOR
        or thread.checked_at is not None
        or any(one.entered_by == Author.COORDINATOR for one in line)
    )


async def tell_of_question(
    data: Transaction, catalog: Catalog, run: Run, question: str
) -> tuple[UUID, ...]:
    """Enter a notice for the question of the first agent of a run.

    In a project where a person answers every question there is none. Return the same
    as ``tell_of_rest``.
    """
    project = await data.projects.of_run(run.id)
    if project is None or project.questions == Mode.MANUAL:
        return ()
    thread = await data.threads.one(run.thread_id)
    if thread is None:
        return ()
    return await _enter(data, catalog, thread, run, NoticeReason.ASKS, question)


async def last_words(data: Transaction, run_id: UUID) -> str:
    """Return the answer of a run, or why it failed. One that was stopped has none."""
    match await data.events.end_of(run_id):
        case AgentFinished(data=finished):
            return finished.result.text + (CUT if finished.result.cut else "")
        case AgentFailed(data=failed):
            return f"{failed.error}: {failed.message.text}"
        case _:
            return ""


async def _enter(
    data: Transaction,
    catalog: Catalog,
    thread: Thread,
    run: Run,
    reason: NoticeReason,
    text: str,
) -> tuple[UUID, ...]:
    """Wake the coordinator for a notice, or let it wait for the next run.

    It is woken for a question, and for every thread that it has to do with.
    """
    project = await data.projects.one(thread.project_id)
    if project is None or not project.notices or thread.kind == ThreadKind.CONSOLE:
        return ()
    if project.archived_at is not None:
        # A person can close a thread there, and no run begins.
        return ()
    line = await data.runs.of_thread(thread.id)
    if reason != NoticeReason.ASKS and not is_of_coordinator(thread, line):
        # The newest one says how the thread stands.
        await data.notices.forget_waiting(thread.id)
        short = shortened(text, MAX_WAITING_NOTICE)
        await data.notices.add(NewNotice(None, run.id, reason, short, wakes=False))
        return ()
    threads = await data.threads.of_project(project.id)
    console = next(one for one in threads if one.kind == ThreadKind.CONSOLE)
    if thread.closed_by_user is not None:
        # A person decided on the thread. That counts as a text in the console does.
        await data.threads.count_notice_runs_anew(console.id)
    waiting = await _waiting_run(data, catalog, project, console)
    if waiting is None:
        return ()
    notice = NewNotice(
        run_id=waiting,
        about=run.id,
        reason=reason,
        text=shortened(text, MAX_NOTICE),
    )
    await data.notices.add(notice)
    begun = await begin_waiting(data, project.id)
    return begun if waiting in begun else (*begun, waiting)


async def _waiting_run(
    data: Transaction, catalog: Catalog, project: Project, console: Thread
) -> UUID | None:
    """Return the run of the console that takes a notice in.

    That is one of notices that waits in the line, or a new one.
    """
    line = await data.runs.of_thread(console.id)
    for one in line:
        if one.state == RunState.WAITING and one.entered_by == Author.SERVER:
            return one.id
    run_id = uuid4()
    try:
        kind = coordinator_of(catalog, project)
    except UnknownTypeError as error:
        # The end of the other run counts more than the notice.
        _log.error("A project gets no notice, since there is no type %s.", error)
        return None
    new = NewRun(
        id=run_id,
        task=_TASK,
        state=RunState.WAITING,
        entered_by=Author.SERVER,
        thread_id=console.id,
        place=len(line) + 1,
    )
    await add_run(data, new, first_agent(catalog, run_id, _TASK, kind))
    return run_id
