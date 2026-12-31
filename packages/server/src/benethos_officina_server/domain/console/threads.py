"""Do with the threads of a project what its coordinator asks.

The console of the coordinator is locked, and so is the project with every thread
of it. A coordinator reaches no other project.
"""

from __future__ import annotations

from collections.abc import Sequence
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
from benethos_officina_server.domain.projects.results import (
    ThreadAtWorkError,
    end_thread,
)
from benethos_officina_server.domain.runs.person import Person, same_words
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.domain.tree.messages import (
    MessageRefusedError,
    deliver,
    write_to,
)
from benethos_officina_server.shared.records import Project, Thread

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


def needs_a_person(project: Project, request: ThreadRequest) -> bool:
    """Say whether a request confirms a result that a person of the project confirms."""
    return (
        isinstance(request, CloseThread)
        and request.take_result
        and project.results == Mode.MANUAL
    )


async def do_with_threads(
    data: Transaction,
    catalog: Catalog,
    project: Project,
    request: ThreadRequest,
    person: Person | None = None,
) -> Outcome:
    """Do what is asked, or raise ``NotDoneError``.

    ``person`` is given for a request that ``needs_a_person``.
    """
    threads = await standings(data, project)
    match request:
        case ListThreads():
            return Outcome(list_of_threads(threads, MAX_TEXT))
        case OpenThread():
            return await _open(data, catalog, project, request)
        case _:
            return await _with_one(data, catalog, project, threads, request, person)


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
    person: Person | None,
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
            spoken = _spoke_of(person, standing.thread, threads)
            return await _close(data, catalog, project, standing, request, spoken)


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


async def _close(
    data: Transaction,
    catalog: Catalog,
    project: Project,
    standing: Standing,
    request: CloseThread,
    spoken: bool,
) -> Outcome:
    """Close a thread. ``spoken`` says whether a person spoke of it in this run."""
    thread = standing.thread
    if thread.state == ThreadState.CLOSED:
        return Outcome("The thread is closed already.")
    if needs_a_person(project, request) and not spoken:
        raise NotDoneError(_A_PERSON_CONFIRMS)
    try:
        effect = await end_thread(
            data, catalog, project, thread, take_result=request.take_result
        )
    except ThreadAtWorkError:
        raise NotDoneError(
            "A run of the thread works or waits, so its result is not final."
        ) from None
    text = "The thread is closed."
    if request.take_result:
        text += _of_a_result(project)
    elif entries := await entries_of(data, project, thread.id):
        text += f"{_ENTRIES}\n{write_entries(entries)}\n"
    if standing.runs:
        text += " What is at work in it or waits in its line still has its turn."
    return Outcome(text, runs=effect.others, thread=thread)


def _spoke_of(
    person: Person | None, thread: Thread, threads: Sequence[Standing]
) -> bool:
    """Say whether a person named a thread. A shared title names none."""
    if person is None:
        return False
    shared = any(
        one.thread.id != thread.id and same_words(one.thread.title, thread.title)
        for one in threads
    )
    return person.spoke_of(thread.short) or (
        not shared and person.spoke_of(thread.title)
    )


def _of_a_result(project: Project) -> str:
    """Say where a new thread finds a result that was taken."""
    if project.repository is None:
        return _NO_REPOSITORY
    if server_for_requests(project) is not None:
        return _REQUESTED
    return _TAKEN if moves_start(project) else _NOT_MOVED


_A_PERSON_CONFIRMS = (
    "In this project a person confirms every result. Use ask_above, name the thread by"
    " its short name, and wait for the answer."
)
_ENTRIES = (
    " These entries of the memory came from it. Mark those as out of date that do not"
    " hold without its work:"
)
_TAKEN = (
    " A worker brings its result into the branch that new threads start from. When that"
    " branch has moved, agents bring both together first. The list of threads says what"
    " became of it. When the result stays out, you get a notice."
)
_REQUESTED = (
    " Its result is pushed to the Git server of the project, where it can be merged. A"
    " new thread finds it once somebody did that. The list of threads says what became"
    " of the push. When it did not work, you get a notice."
)
_NOT_MOVED = (
    " The project does not move the branch that new threads start from. So a new thread"
    " does not find the result there."
)
_NO_REPOSITORY = (
    " The project has no repository. What its agents saved stays in the files of the"
    " project, and new threads find it there."
)


def _with(run_id: UUID, begun: tuple[UUID, ...]) -> tuple[UUID, ...]:
    return begun if run_id in begun else (*begun, run_id)
