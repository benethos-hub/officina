"""Write what an agent of a console gets at the begin of its turn."""

from __future__ import annotations

from collections.abc import Sequence

from agent_xt_common.messaging.console import (
    MAX_NOTICES,
    MAX_OVERVIEW,
    ConsoleBriefing,
)
from agent_xt_common.states import Author, NoticeReason, ThreadKind
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.console.conversation import (
    SummarySizes,
    conversation_before,
)
from agent_xt_server.domain.console.notes import list_of_notes
from agent_xt_server.domain.console.overview import (
    Standing,
    list_of_threads,
    standings,
)
from agent_xt_server.domain.runs.notices import MAX_NOTICE
from agent_xt_server.domain.texts import shortened
from agent_xt_server.shared.records import Note, Notice, Run


async def console_briefing(
    data: Transaction, run: Run, sizes: SummarySizes
) -> ConsoleBriefing | None:
    """Return what the coordinator gets, or ``None`` for a run of another thread."""
    if run.thread_id is None or run.place is None:
        return None
    thread = await data.threads.one(run.thread_id)
    project = await data.projects.of_run(run.id)
    if thread is None or project is None or thread.kind != ThreadKind.CONSOLE:
        return None
    notices = await data.notices.of_run(run.id)
    folds = run.folds_to is not None
    return ConsoleBriefing(
        place=run.place,
        conversation=await conversation_before(data, run),
        folds=folds,
        summary_size=sizes.conversation if folds else sizes.run,
        notices=write_notices(notices) if notices else None,
        overview=write_overview(
            project.repository,
            await standings(data, project),
            await data.notes.every(thread.id),
        ),
        papers=project.papers,
        results=project.results,
        questions=project.questions,
    )


def write_overview(
    repository: str | None, threads: Sequence[Standing], notes: list[Note]
) -> str:
    """Write what the project has, how its threads stand and which notes there are.

    Of too many threads the last ones are left out. Every note is named.
    """
    of_notes = f"Your notes, each with its first line:\n{list_of_notes(notes)}"
    has = _NO_REPOSITORY
    if repository is not None:
        has = f"The project has the repository {repository}."
    before = f"{has}\n\nThe threads of the project:\n"
    room = MAX_OVERVIEW - len(of_notes) - len(before) - 2
    return f"{before}{list_of_threads(threads, room)}\n\n{of_notes}"


_NO_REPOSITORY = (
    "The project has no repository. An agent whose type works on files has an empty"
    " folder there, in which it can write files and run commands. The folder is removed"
    " when the agent ends, so only its answer lasts. Do not hand a task to a thread"
    " that needs a repository or a file that lasts. Tell the person that the project"
    " has no repository and that this is why."
)


def write_notices(notices: Sequence[Notice]) -> str:
    """Write the notices of a run in the order in which they came.

    When they are too long together, each of them is shortened alike. The oldest are
    left out last.
    """
    for size in (MAX_NOTICE, 2_000, 1_000, 500, 200):
        text = "\n\n".join(write_notice(one, size) for one in notices)
        if len(text) <= MAX_NOTICES:
            return text
    left = [write_notice(one, 200) for one in notices]
    while len(text := _with_rest(left, len(notices))) > MAX_NOTICES:
        del left[0]
    return text


def _with_rest(left: list[str], count: int) -> str:
    return "\n\n".join([f"The oldest {count - len(left)} are left out.", *left])


def write_notice(notice: Notice, size: int = MAX_NOTICE) -> str:
    """Write one notice. With the given size nothing of what is stored is cut."""
    by = "you" if notice.opened_by == Author.COORDINATOR else "a person"
    text = (
        f"Thread {notice.short}: {notice.thread}. Opened by {by}."
        f" {_REASONS[notice.reason].format(run=notice.place)}"
    )
    if notice.text:
        text += f"\n{shortened(notice.text, size)}"
    return text


_REASONS = {
    NoticeReason.FINISHED: "It is at rest. Run {run} has finished with this answer:",
    NoticeReason.FAILED: "Its line is held, since run {run} failed:",
    NoticeReason.STOPPED: "Its line is held, since run {run} was stopped.",
    NoticeReason.ASKS: "The first agent of run {run} asks and waits for an answer:",
}
