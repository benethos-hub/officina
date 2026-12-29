"""Do with the threads of a project what its coordinator asks.

The console of the coordinator is locked, and so is the project with every thread
of it. A coordinator reaches no other project.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from agent_xt_common.messaging.console import (
    AddTask,
    AnswerThread,
    CloseThread,
    ListThreads,
    MessageThread,
    Mode,
    OpenThread,
    ReadThread,
    ReleaseThread,
)
from agent_xt_common.messaging.tree import Answer
from agent_xt_common.states import Author, ThreadState
from agent_xt_common.texts import MAX_TEXT
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.console.overview import (
    Standing,
    list_of_threads,
    place_of,
    standings,
    whole_thread,
)
from agent_xt_server.domain.projects.opening import (
    NewTask,
    enter_run,
    open_thread,
    release_line,
)
from agent_xt_server.domain.texts import shortened
from agent_xt_server.domain.tree.messages import (
    MessageRefusedError,
    deliver,
    write_to,
)
from agent_xt_server.shared.records import Project, Thread

ThreadRequest = (
    ListThreads
    | OpenThread
    | AddTask
    | ReadThread
    | MessageThread
    | AnswerThread
    | ReleaseThread
    | CloseThread
)

_FROM = "The coordinator of the project writes:\n\n"


class NotDoneError(Exception):
    """Something cannot be done. The text tells the coordinator why.

    Nothing was changed then.
    """


@dataclass(frozen=True)
class Outcome:
    """What the coordinator is told, and what changed."""

    text: str
    # Runs that are new or begin now.
    runs: tuple[UUID, ...] = ()
    # The run with an agent that got a text.
    written_to: UUID | None = None
    # A thread that is new or changed.
    thread: Thread | None = None


async def do_with_threads(
    data: Transaction, catalog: Catalog, project: Project, request: ThreadRequest
) -> Outcome:
    """Do what is asked, or raise ``NotDoneError``."""
    threads = await standings(data, project)
    match request:
        case ListThreads():
            return Outcome(list_of_threads(threads, MAX_TEXT))
        case OpenThread():
            return await _open(data, catalog, project, request)
        case _:
            return await _with_one(data, catalog, project, threads, request)


async def _open(
    data: Transaction, catalog: Catalog, project: Project, request: OpenThread
) -> Outcome:
    by = Author.COORDINATOR
    thread = await open_thread(data, project.id, request.title, by=by)
    run_id, begun = await enter_run(data, catalog, thread, NewTask(request.task, by))
    text = (
        f"The thread is open. Its short name is {thread.short}. Its first task is"
        f" entered. {place_of(run_id, begun, project)}"
    )
    return Outcome(text, runs=_with(run_id, begun), thread=thread)


async def _with_one(
    data: Transaction,
    catalog: Catalog,
    project: Project,
    threads: list[Standing],
    request: AddTask
    | ReadThread
    | MessageThread
    | AnswerThread
    | ReleaseThread
    | CloseThread,
) -> Outcome:
    found = [one for one in threads if one.thread.short == request.thread]
    if not found:
        raise NotDoneError(f"The project has no thread {request.thread}.")
    (standing,) = found
    match request:
        case AddTask(task=task):
            return await _add(data, catalog, project, standing.thread, task)
        case ReadThread():
            return Outcome(shortened(await whole_thread(data, standing), MAX_TEXT))
        case MessageThread(text=text):
            return await _write(data, standing, text)
        case AnswerThread(answer=answer):
            return await _answer(data, project, standing, answer)
        case ReleaseThread():
            return await _release(data, standing.thread)
        case CloseThread():
            return await _close(data, standing)


async def _add(
    data: Transaction, catalog: Catalog, project: Project, thread: Thread, task: str
) -> Outcome:
    if thread.state == ThreadState.CLOSED:
        raise NotDoneError(f"The thread {thread.short} is closed. Open a new one.")
    new = NewTask(task, Author.COORDINATOR)
    run_id, begun = await enter_run(data, catalog, thread, new)
    text = f"The task is entered. {place_of(run_id, begun, project)}"
    if thread.held:
        text = (
            "The task is entered. The line of the thread is held, so nothing of it"
            " begins before you use release_thread."
        )
    return Outcome(text, runs=_with(run_id, begun))


async def _write(data: Transaction, standing: Standing, text: str) -> Outcome:
    run = standing.at_work
    if run is None:
        raise NotDoneError(
            f"No agent is at work in the thread {standing.thread.short}. Use add_task."
        )
    root, *_ = await data.agents.of_run(run.id)
    try:
        await write_to(data, root.id, _FROM + text)
    except MessageRefusedError as error:
        raise NotDoneError(str(error)) from None
    return Outcome("The agent reads it with its next request.", written_to=run.id)


async def _answer(
    data: Transaction, project: Project, standing: Standing, answer: str
) -> Outcome:
    if project.questions == Mode.MANUAL:
        raise NotDoneError("In this project a person answers every question.")
    run = standing.at_work
    if run is None:
        raise NotDoneError("The thread has no question. No agent is at work in it.")
    root, *_ = await data.agents.of_run(run.id)
    if root.question is None:
        if await data.calls.was_answered(root.id):
            return Outcome("The question is answered already. Yours was not needed.")
        raise NotDoneError("The thread has no question.")
    await deliver(data, None, Answer(to=root.id, text=answer))
    return Outcome("The agent goes on with your answer.", written_to=run.id)


async def _release(data: Transaction, thread: Thread) -> Outcome:
    if not thread.held:
        return Outcome("Nothing holds the line of the thread.")
    begun = await release_line(data, thread)
    return Outcome("The line goes on.", runs=begun, thread=thread)


async def _close(data: Transaction, standing: Standing) -> Outcome:
    thread = standing.thread
    if thread.state == ThreadState.CLOSED:
        return Outcome("The thread is closed already.")
    await data.threads.close(thread.id)
    text = "The thread is closed."
    if standing.runs:
        text += " What is at work in it or waits in its line still has its turn."
    return Outcome(text, thread=thread)


def _with(run_id: UUID, begun: tuple[UUID, ...]) -> tuple[UUID, ...]:
    return begun if run_id in begun else (*begun, run_id)
