"""Say in words how the threads of a project stand."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_common.states import (
    Author,
    ResultState,
    RunState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.projects.record import chat_before, write_record
from benethos_officina_server.domain.runs.line import ENDS
from benethos_officina_server.domain.runs.results import why_in_words
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.shared.records import Project, Run, Thread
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
    waiting = await data.waiting.every(project.id)
    found = [
        Standing(
            thread,
            tuple(one for one in unfinished if one.thread_id == thread.id),
            tuple(one for one in waiting if one.thread_id == thread.id),
            project.repository is not None,
            await data.runs.one(thread.held_by) if thread.held_by else None,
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
    if thread.result is not None:
        if standing.has_repository:
            parts.append(_RESULTS[thread.result.state])
        if (why := why_in_words(thread.result)) is not None:
            parts.append(why)
        if (made := thread.result.request_to_merge) is not None:
            parts.append(f"Its address is {made.address}.")
    parts += _line_of(standing)
    for one in standing.waiting:
        if one.command is not None:
            parts.append("A command waits for a person.")
        elif one.question is not None:
            question = " ".join(one.question.split())
            parts.append(f"It asks: {shortened(question, _QUESTION)}")
    return " ".join(parts)


def _line_of(standing: Standing) -> list[str]:
    """Say what happens in the line of a thread."""
    thread, parts = standing.thread, []
    run = standing.at_work
    if run is not None:
        parts.append(f"Run {run.place} is at work.")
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


def _why_held(run: Run | None) -> str:
    if run is None:
        return "Its line is held."
    if run.state == RunState.STOPPED:
        # Nothing but a person stops a run of a thread.
        return f"Its line is held, since a person stopped run {run.place}."
    return f"Its line is held, since run {run.place} failed."


_RESULTS = {
    ResultState.NOT_ASKED: "Its result was not brought into the start of new threads.",
    ResultState.WAITING: "Its result is confirmed and waits for a worker.",
    ResultState.JOINING: "The start of new threads holds other work. An agent brings"
    " its result together with that.",
    ResultState.BROUGHT_IN: "New threads start with its result.",
    ResultState.BESIDE: "Its result was not brought in.",
    ResultState.IN_USE: "Its result was not brought in. The branch that new threads"
    " start from is in use in the repository.",
    ResultState.NOTHING: "It left nothing to bring in.",
    ResultState.FAILED: "Its result was not brought in, since no worker could do it.",
    ResultState.REQUESTING: "An agent pushes its result to the Git server.",
    ResultState.REQUESTED: "A request to merge its result was made at the Git server."
    " What became of it there is not known here.",
    ResultState.PUSHED: "Its result was pushed to the Git server. A person makes the"
    " request to merge it there.",
    ResultState.NOT_REQUESTED: "There is no request to merge for its result.",
}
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
