"""Do with the threads of a project what its coordinator asks.

The console of the coordinator is locked, and so is the project with every thread
of it. A coordinator reaches no other project.
"""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messaging.console import (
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
from benethos_officina_common.messaging.tree import Answer
from benethos_officina_common.states import Author, ThreadState
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.bringing_in import (
    moves_start,
    server_for_requests,
)
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.console.overview import (
    Standing,
    list_of_threads,
    place_of,
    standings,
    whole_thread,
)
from benethos_officina_server.domain.memory.offers import entries_of
from benethos_officina_server.domain.memory.wording import write_entries
from benethos_officina_server.domain.projects.opening import (
    NewTask,
    enter_run,
    open_thread,
    release_line,
)
from benethos_officina_server.domain.projects.opening_again import (
    ResultOnItsWayError,
    open_again,
)
from benethos_officina_server.domain.projects.results import (
    ThreadAtWorkError,
    end_thread,
)
from benethos_officina_server.domain.runs.results_in_words import (
    NO_REPOSITORY,
    NOT_MOVED,
)
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.domain.tree.messages import (
    MessageRefusedError,
    deliver,
    write_to,
)
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.runs import Run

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


async def do_with_threads(
    data: Transaction,
    catalog: Catalog,
    project: Project,
    run: Run,
    request: ThreadRequest,
) -> Outcome:
    """Do what is asked, or raise ``NotDoneError``.

    ``run`` is the one of the console in which the coordinator asks.
    """
    threads = await standings(data, project)
    match request:
        case ListThreads():
            return Outcome(list_of_threads(threads, MAX_TEXT))
        case OpenThread():
            return await _open(data, catalog, project, request)
        case _:
            return await _with_one(data, catalog, project, run, threads, request)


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
    run: Run,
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
        case CloseThread(take_result=True) if project.results == Mode.MANUAL:
            return await _put_before_a_person(data, project, run, standing)
        case CloseThread(take_result=take_result):
            return await _close(data, catalog, project, standing, take_result)


async def _add(
    data: Transaction, catalog: Catalog, project: Project, thread: Thread, task: str
) -> Outcome:
    """Enter a task. A closed thread is opened again for it."""
    is_closed = thread.state == ThreadState.CLOSED
    if is_closed:
        try:
            thread = await open_again(data, project, thread)
        except ResultOnItsWayError as error:
            raise NotDoneError(str(error)) from None
    new = NewTask(task, Author.COORDINATOR)
    run_id, begun = await enter_run(data, catalog, thread, new)
    text = f"The task is entered. {place_of(run_id, begun, project)}"
    if thread.held:
        text = (
            "The task is entered. The line of the thread is held, so nothing of it"
            " begins before you use release_thread."
        )
    if not is_closed:
        return Outcome(text, runs=_with(run_id, begun))
    before = "" if thread.taken_before is None else f" {_TAKEN_BEFORE}"
    text = f"The thread is open again. {text}{before}"
    return Outcome(text, runs=_with(run_id, begun), thread=thread)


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
            return Outcome(
                "The question is answered already. Your answer was not used."
            )
        raise NotDoneError("The thread has no question.")
    await deliver(data, None, Answer(to=root.id, text=answer))
    return Outcome("The agent goes on with your answer.", written_to=run.id)


async def _release(data: Transaction, thread: Thread) -> Outcome:
    if not thread.held:
        return Outcome("Nothing holds the line of the thread.")
    begun = await release_line(data, thread)
    return Outcome("The line goes on.", runs=begun, thread=thread)


async def _put_before_a_person(
    data: Transaction, project: Project, run: Run, standing: Standing
) -> Outcome:
    """Let a person confirm a result that the coordinator found right in a run.

    The thread stays open until then. A further task takes it back.
    """
    thread = standing.thread
    if thread.state == ThreadState.CLOSED:
        return Outcome(_CLOSED_ALREADY)
    if standing.runs:
        raise NotDoneError(_NOT_FINAL)
    if thread.to_confirm:
        return Outcome(_WAITS_ALREADY)
    await data.threads.set_checked(thread.id, run.id)
    text = _A_PERSON_CONFIRMS
    if project.notices:
        text += " You get a notice once the person has decided."
    return Outcome(text, thread=thread)


async def _close(
    data: Transaction,
    catalog: Catalog,
    project: Project,
    standing: Standing,
    take_result: bool,
) -> Outcome:
    thread = standing.thread
    if thread.state == ThreadState.CLOSED:
        return Outcome(_CLOSED_ALREADY)
    try:
        effect = await end_thread(
            data, catalog, project, thread, take_result=take_result
        )
    except ThreadAtWorkError:
        raise NotDoneError(_NOT_FINAL) from None
    text = "The thread is closed."
    if take_result:
        text += f" {_of_a_result(project)}"
    elif entries := await entries_of(data, project, thread.id):
        text += f"{_ENTRIES}\n{write_entries(entries)}\n"
    if standing.runs:
        text += " What is at work in it or waits in its line still has its turn."
    return Outcome(text, runs=effect.others, thread=thread)


def _of_a_result(project: Project) -> str:
    """Say where a new thread finds a result that was taken."""
    if project.repository is None:
        return NO_REPOSITORY
    if server_for_requests(project) is not None:
        return _REQUESTED
    return _TAKEN if moves_start(project) else NOT_MOVED


_CLOSED_ALREADY = "The thread is closed already."
_TAKEN_BEFORE = (
    "What was confirmed of it before stays so. What comes now is confirmed anew."
)
_NOT_FINAL = "A run of the thread works or waits, so its result is not final."
# The web interface knows both of these by the words "result waits for a person".
_A_PERSON_CONFIRMS = (
    "In this project a person confirms every result. So the thread stays open, and its"
    " result waits for a person now, on the page of the thread. Do not wait for the"
    " decision. Say in your answer what you checked and what you could not check."
)
_WAITS_ALREADY = (
    "The thread is open, and its result waits for a person already, on the page of the"
    " thread."
)
_ENTRIES = (
    " These entries of the memory came from it. Mark those as out of date that do not"
    " hold without its work:"
)
_TAKEN = (
    "A worker brings its result into the branch that new threads start from. When that"
    " branch has moved, agents bring both together first. The list of threads says what"
    " became of it. When the result stays out, you get a notice."
)
_REQUESTED = (
    "Its result is pushed to the Git server of the project, where it can be merged. A"
    " new thread finds it once somebody did that. The list of threads says what became"
    " of the push. When it did not work, you get a notice."
)


def _with(run_id: UUID, begun: tuple[UUID, ...]) -> tuple[UUID, ...]:
    return begun if run_id in begun else (*begun, run_id)
