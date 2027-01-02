"""Say in words how the threads of a project stand."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.states import (
    Author,
    RunState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.projects.record import chat_before, write_record
from benethos_officina_server.domain.runs.line import ENDS
from benethos_officina_server.domain.runs.pausing import WHY_PAUSED
from benethos_officina_server.domain.runs.results_in_words import (
    WHAT_BECAME,
    taken_before_in_words,
    why_in_words,
)
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.runs import Run
from benethos_officina_server.shared.waiting import WaitingForPerson

# How much of a question stands in a list.
_QUESTION = 200
# How much of the last answer the reader of a thread gets.
_ANSWER = 8_000


@dataclass(frozen=True)
class Standing:
    """A thread with its unfinished runs and what waits in it for somebody."""

    thread: Thread
    runs: tuple[Run, ...]
    waiting: tuple[WaitingForPerson, ...]
    # Without one there is no start of new threads that could lack a result.
    has_repository: bool = True
    # The run that holds the line.
    held_by: Run | None = None
    # Why agents of its run are paused, each reason once.
    paused: tuple[PauseReason, ...] = ()

    @property
    def at_work(self) -> Run | None:
        """The run that has begun and not ended."""
        begun = (one for one in self.runs if one.state != RunState.WAITING)
        return next(begun, None)


async def standings(data: Transaction, project: Project) -> list[Standing]:
    """Return the threads of a project without its console.

    Those that are open come first, and the newest first among them.
    """
    unfinished = await data.runs.unfinished(project.id)
    waiting = await data.waiting.every(project.id, by=None)
    paused = await data.waiting_pauses.of_project(project.id)
    found = [
        Standing(
            thread,
            tuple(one for one in unfinished if one.thread_id == thread.id),
            tuple(one for one in waiting if one.thread_id == thread.id),
            project.repository is not None,
            await data.runs.one(thread.held_by) if thread.held_by else None,
            tuple(reason for of_thread, reason in paused if of_thread == thread.id),
        )
        for thread in await data.threads.of_project(project.id)
        if thread.kind == ThreadKind.WORK
    ]
    return sorted(found, key=lambda one: one.thread.state == ThreadState.CLOSED)


def list_of_threads(threads: Sequence[Standing], size: int) -> str:
    """Write one line for each thread, as many as fit into a size."""
    if not threads:
        return "The project has no thread yet."
    lines = [f"- {_name(one.thread)}. {in_words(one)}" for one in threads]
    left_out = 0
    while len(text := "\n".join(lines) + _more(left_out)) > size:
        lines.pop()
        left_out += 1
    return text


def _more(left_out: int) -> str:
    return f"\n{left_out} more are left out." if left_out else ""


def _name(thread: Thread) -> str:
    return f"{thread.short}: {thread.title}"


def in_words(standing: Standing) -> str:
    """Say who opened a thread and what happens in it now."""
    thread = standing.thread
    parts = [f"Opened by {_BY[thread.opened_by]}."]
    if thread.state == ThreadState.CLOSED:
        parts.append("Closed.")
    parts += _of_result(thread, standing.has_repository)
    if thread.to_confirm:
        parts.append("You checked its result, and it waits for a person to confirm it.")
    parts += _line_of(standing)
    for one in standing.waiting:
        if one.command is not None:
            parts.append("A command waits for a person.")
        elif one.question is not None:
            question = " ".join(one.question.split())
            parts.append(f"It asks: {shortened(question, _QUESTION)}")
    return " ".join(parts)


def _of_result(thread: Thread, there: bool) -> list[str]:
    """Say what became of the result of a thread. ``there`` is for a repository.

    One that was taken before is told as long as no later one holds its work.
    """
    parts, result, before = [], thread.result, thread.taken_before
    given_up = thread.state == ThreadState.CLOSED and not (result and result.taken)
    if before is not None and (given_up or thread.state == ThreadState.OPEN):
        parts.append(
            taken_before_in_words(before, has_repository=there, given_up=given_up)
        )
        if given_up:
            return parts
    if result is None:
        return parts
    if there:
        parts.append(WHAT_BECAME[result.state])
    if (why := why_in_words(result)) is not None:
        parts.append(why)
    if result.request_to_merge is not None:
        parts.append(f"Its address is {result.request_to_merge.address}.")
    return parts


def _line_of(standing: Standing) -> list[str]:
    """Say what happens in the line of a thread."""
    thread, parts = standing.thread, []
    run = standing.at_work
    if run is not None:
        parts.append(f"Run {run.place} is at work.")
        parts += [_why_paused(reason) for reason in standing.paused]
    elif thread.held:
        parts.append(_why_held(standing.held_by))
    elif standing.runs:
        parts.append("It waits for its place, since enough threads are at work.")
    elif thread.state == ThreadState.OPEN:
        parts.append("It is at rest.")
    waiting = sum(one.state == RunState.WAITING for one in standing.runs)
    if waiting:
        parts.append(f"Tasks that wait in its line: {waiting}.")
    return parts


def _why_paused(reason: PauseReason) -> str:
    goes_on = (
        "It goes on by itself when that is over."
        if reason == "provider_away"
        else "It waits until a person lets it go on."
    )
    return f"An agent of it is paused, since {WHY_PAUSED[reason]}. {goes_on}"


def _why_held(run: Run | None) -> str:
    if run is None:
        return "Its line is held."
    if run.state == RunState.STOPPED:
        # Nothing but a person stops a run of a thread.
        return f"Its line is held, since a person stopped run {run.place}."
    return f"Its line is held, since run {run.place} failed."


_BY = {
    Author.PERSON: "a person",
    Author.COORDINATOR: "you",
    Author.SERVER: "the server",
}


async def whole_thread(data: Transaction, standing: Standing) -> str:
    """Write how a thread stands, the record of its runs and its last answer."""
    thread = standing.thread
    parts = [f"Thread {_name(thread)}. {in_words(standing)}"]
    runs = await data.runs.of_thread(thread.id)
    left = [one.branch for one in runs if one.branch is not None]
    if branch := thread.branch or (left[-1] if left else None):
        parts.append(f"Its work lies in the branch {branch}.")
    parts += [
        f"The whole question:\n{one.question}"
        for one in standing.waiting
        if one.question is not None
    ]
    if earlier := await data.runs.earlier(thread.id, len(runs) + 1):
        chat = await chat_before(data, thread)
        parts.append(write_record(thread.title, earlier, chat=chat))
        ended = [one for one in earlier if one.state in ENDS]
        if ended and ended[-1].answer is not None:
            answer = shortened(ended[-1].answer, _ANSWER)
            parts.append(f"The answer of run {ended[-1].place}:\n{answer}")
    else:
        parts.append("No run of it has begun yet.")
    return "\n\n".join(parts)


def place_of(run_id: UUID, begun: Sequence[UUID], project: Project) -> str:
    """Say whether a new run has begun."""
    if run_id in begun:
        return "It has begun."
    return (
        "It waits in line. It begins when the runs before it have ended and fewer"
        f" than {project.threads_at_work} threads of the project are at work."
    )
