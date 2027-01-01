"""Write down what the earlier runs of a thread were asked and answered.

The first agent of a run gets this record. No model writes or shortens it.
"""

from __future__ import annotations

from dataclasses import dataclass

from benethos_officina_common.messaging.turns import MAX_CHAT_SUMMARY, MAX_RECORD
from benethos_officina_common.states import (
    Author,
    RunPurpose,
    RunState,
    ThreadKind,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.copies import left_in_thread
from benethos_officina_server.domain.runs.results_in_words import taken_before_in_words
from benethos_officina_server.domain.texts import shortened, without_middle
from benethos_officina_server.shared.projects import Project, Thread
from benethos_officina_server.shared.runs import EarlierRun, Run

_MAX_BRANCHES = 10
_MAX_FILES = 10


@dataclass(frozen=True)
class _Sizes:
    """How much of each text a record holds."""

    task: int
    answer: int
    newest_task: int
    newest_answer: int


_ALIKE = _Sizes(1_000, 1_500, newest_task=1_000, newest_answer=1_500)
# The next task often replies to the end of the newest answer. The first sizes with
# which the record fits count. The newest answer goes before the newest task.
RECORD_OF_A_RUN = (
    _Sizes(1_000, 1_500, newest_task=4_000, newest_answer=4_000),
    _Sizes(1_000, 1_500, newest_task=1_000, newest_answer=4_000),
    _Sizes(300, 300, newest_task=1_000, newest_answer=4_000),
    _Sizes(300, 300, newest_task=1_000, newest_answer=2_500),
    _ALIKE,
)


async def record_for(
    data: Transaction, project: Project | None, run: Run
) -> str | None:
    """Return the record of the runs before one, or ``None`` when there is none.

    A run that never began left nothing and is not part of it. A run of a console
    gets no record. Its coordinator wrote a summary of each run instead. A run for the
    upkeep needs none. A run for a request to merge gets none either. What it writes
    leaves the system, and it stands on the commits alone.
    """
    if project is None:
        return None
    if run.purpose == RunPurpose.REQUEST_TO_MERGE:
        return None
    thread = await data.threads.one(run.thread_id)
    if thread is None or thread.kind != ThreadKind.WORK:
        return None
    earlier = await data.runs.earlier(run.thread_id, run.place)
    if not earlier:
        return None
    lies = await _where_work_lies(data, project, run, thread)
    parts = [] if lies is None else [lies]
    if thread.taken_before is not None:
        there = project.repository is not None
        parts.append(taken_before_in_words(thread.taken_before, has_repository=there))
    work = "\n".join(parts) or None
    chat = await chat_before(data, thread)
    return write_record(thread.title, earlier, work, chat, sizes=RECORD_OF_A_RUN)


@dataclass(frozen=True)
class ChatBefore:
    """What a record says of the chat that its thread began as."""

    # The last run of the chat.
    after_run: int
    # The summary of the runs up to one of them, when the chat was that long.
    summed_up_to: int = 0
    summary: str | None = None


async def chat_before(data: Transaction, thread: Thread) -> ChatBefore | None:
    """Return the chat that a thread began as, or ``None`` when it was none."""
    if thread.from_chat is None:
        return None
    last = thread.from_chat.after_run
    fold = await data.conversations.newest_fold(thread.id, last + 1)
    if fold is None:
        return ChatBefore(last)
    return ChatBefore(last, fold.folds_to, fold.conversation)


async def _where_work_lies(
    data: Transaction, project: Project, run: Run, thread: Thread
) -> str | None:
    """Say in which branch the runs before one left their work, if they left any.

    The answer of an earlier run can name its branch too. An agent that knows no more
    takes that one for the branch of its own work.
    """
    lasting = project.lasting_branches
    if not lasting and run.purpose is not None:
        # A run that brings a result in or checks one can begin with something else.
        return None
    branch = thread.branch if lasting else await left_in_thread(data, project, run)
    if branch is None:
        return None
    lies = f"The work of its runs lies in the branch {branch}"
    if lasting:
        # The instructions of its agents say how a run goes on.
        return f"{lies}."
    return (
        f"{lies}, which stays as it is. This run begins with that work, in a new branch"
        " that the system makes. Nobody has to create one or switch to one. An agent"
        " finds the work in its copy, so a task for another agent names no branch to"
        " work on."
    )


def write_record(
    title: str,
    earlier: list[EarlierRun],
    work: str | None = None,
    chat: ChatBefore | None = None,
    *,
    sizes: tuple[_Sizes, ...] = (_ALIKE,),
) -> str:
    """Write the record. The oldest runs are left out when it is too long.

    ``earlier`` holds at least one run, in their order. The newest one fits.
    ``work`` says where the work of the runs lies, when they left any, and what of it
    was taken before the thread was opened again. The summary of a ``chat`` takes the
    place of the runs that it sums up, and has room of its own.
    """
    about = f"The thread has the title: {title}"
    if chat is not None:
        about += f"\n{_about(chat)}"
        earlier = [one for one in earlier if one.place > chat.summed_up_to] or earlier
    if work is not None:
        about += f"\n{work}"
    size = _size_of(chat)
    newest = _Newest.of(earlier)
    for each in sizes:
        parts = {one.place: _part(one, each, newest) for one in earlier}
        record = _fitting(about, parts, {newest.run, newest.task, newest.answer}, size)
        if len(record) <= size:
            return record
    return _fitting(about, parts, {newest.run}, size)


def _about(chat: ChatBefore) -> str:
    runs = "run 1 was" if chat.after_run == 1 else f"runs 1 to {chat.after_run} were"
    text = (
        f"It began as a chat of a person with an agent: {runs} that chat. That agent"
        " knew nothing of this project."
    )
    if chat.summary is None:
        return text
    summary = without_middle(chat.summary, MAX_CHAT_SUMMARY)
    return f"{text} What was said up to run {chat.summed_up_to}, summed up:\n{summary}"


def _size_of(chat: ChatBefore | None) -> int:
    """Return how long a record can be. The summary of a chat has room of its own."""
    if chat is None or chat.summary is None:
        return MAX_RECORD
    return MAX_RECORD + min(len(chat.summary), MAX_CHAT_SUMMARY)


@dataclass(frozen=True)
class _Newest:
    """The places of the newest run, the newest task and the newest answer.

    A run that failed has no answer. A task that the server wrote does not count,
    since nobody refers to it.
    """

    run: int
    task: int | None
    answer: int | None

    @classmethod
    def of(cls, earlier: list[EarlierRun]) -> _Newest:
        tasks = [one.place for one in earlier if one.entered_by != Author.SERVER]
        answers = [one.place for one in earlier if one.answer is not None]
        return cls(
            earlier[-1].place,
            tasks[-1] if tasks else None,
            answers[-1] if answers else None,
        )


def _fitting(
    about: str, parts: dict[int, str], kept: set[int | None], size: int
) -> str:
    """Leave the oldest runs out until the record fits or only the kept ones stay."""
    left = dict(parts)
    others = [place for place in parts if place not in kept]
    while len(record := _joined(about, len(parts) - len(left), left)) > size:
        if not others:
            break
        del left[others.pop(0)]
    return record


def _joined(about: str, left_out: int, parts: dict[int, str]) -> str:
    if left_out:
        runs = "One run is" if left_out == 1 else f"{left_out} runs are"
        about += f"\nThe record was too long. {runs} left out."
    return "\n\n".join([about, *parts.values()])


def _part(run: EarlierRun, sizes: _Sizes, newest: _Newest) -> str:
    if run.place == newest.task:
        task = without_middle(run.task, sizes.newest_task)
    else:
        task = shortened(run.task, sizes.task)
    # A record is of a thread, and there only a person stops a run.
    by = " by a person" if run.state == RunState.STOPPED else ""
    text = f"Run {run.place}, {run.state}{by}.\nIts task: {task}"
    if run.given:
        text += f"\nThese files came with it: {_named(run.given, _MAX_FILES)}"
    if run.answer is not None:
        if run.place == newest.answer:
            answer = without_middle(run.answer, sizes.newest_answer)
        else:
            answer = shortened(run.answer, sizes.answer)
        text += f"\nIts answer: {answer}"
    if run.files:
        named = _named(run.files, _MAX_FILES)
        text += f"\nIt saved these files of the project: {named}"
    if run.unfinished:
        named = _named(run.unfinished, _MAX_BRANCHES)
        text += f"\nWork of agents that did not finish lies in: {named}"
    return text


def _named(names: tuple[str, ...], most: int) -> str:
    more = len(names) - most
    return ", ".join(names[:most]) + (f" and {more} more" if more > 0 else "")
