"""Tell the console of a project that a thread came to rest or asks something.

A notice becomes a run of the coordinator. Notices that wait together become one.
All of it happens in the transaction that stores the reason for a notice, so none
is lost and none comes twice.
"""

from __future__ import annotations

import logging
from uuid import UUID, uuid4

from benethos_officina_common.messaging.console import Mode
from benethos_officina_common.messaging.events import AgentFailed, AgentFinished
from benethos_officina_common.states import Author, NoticeReason, RunState, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.first_agents import (
    UnknownTypeError,
    add_run,
    coordinator_of,
    first_agent,
)
from benethos_officina_server.domain.runs.line import begin_waiting
from benethos_officina_server.domain.texts import CUT, shortened
from benethos_officina_server.shared.notices import (
    NewNotice,
)
from benethos_officina_server.shared.records import (
    NewRun,
    Project,
    Run,
    Thread,
)

# How much of an answer or a question a notice holds.
MAX_NOTICE = 4_000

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

_log = logging.getLogger(__name__)


async def tell_of_rest(
    data: Transaction, catalog: Catalog, run: Run, state: RunState
) -> tuple[UUID, ...]:
    """Enter a notice when the end of a run brought its thread to rest.

    A thread rests when its line is empty or held. Return the runs of the console
    that are new, begin now or got the notice.
    """
    if run.thread_id is None:
        return ()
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


async def tell_of_question(
    data: Transaction, catalog: Catalog, run: Run, question: str
) -> tuple[UUID, ...]:
    """Enter a notice for the question of the first agent of a run.

    In a project where a person answers every question there is none. Return the same
    as ``tell_of_rest``.
    """
    project = await data.projects.of_run(run.id)
    if project is None or run.thread_id is None or project.questions == Mode.MANUAL:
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
    project = await data.projects.one(thread.project_id)
    if project is None or not project.notices or thread.kind == ThreadKind.CONSOLE:
        return ()
    waiting = await _waiting_run(data, catalog, project)
    if waiting is None:
        return ()
    notice = NewNotice(
        run_id=waiting,
        thread_id=thread.id,
        about=run.id,
        reason=reason,
        text=shortened(text, MAX_NOTICE),
    )
    await data.notices.add(notice)
    begun = await begin_waiting(data, project.id)
    return begun if waiting in begun else (*begun, waiting)


async def _waiting_run(
    data: Transaction, catalog: Catalog, project: Project
) -> UUID | None:
    """Return the run of the console that takes a notice in.

    That is one of notices that waits in the line, or a new one.
    """
    threads = await data.threads.of_project(project.id)
    console = next(one for one in threads if one.kind == ThreadKind.CONSOLE)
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
