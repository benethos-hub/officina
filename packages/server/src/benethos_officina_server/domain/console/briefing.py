"""Write what an agent of a console gets at the start of its turn."""

from __future__ import annotations

from collections.abc import Sequence

from benethos_officina_common.messaging.console import (
    MAX_NOTICES,
    MAX_OTHER_THREADS,
    MAX_OVERVIEW,
    ConsoleBriefing,
)
from benethos_officina_common.states import Author, NoticeReason, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.conversation import (
    SummarySizes,
    conversation_before,
)
from benethos_officina_server.domain.console.overview import (
    Standing,
    list_of_threads,
    standings,
)
from benethos_officina_server.domain.console.repository import (
    about_places,
    about_repository,
)
from benethos_officina_server.domain.memory.notes import Note, list_of_notes, notes_in
from benethos_officina_server.domain.memory.offers import news_of_points
from benethos_officina_server.domain.runs.notices import MAX_NOTICE
from benethos_officina_server.domain.runs.past_notices import still_true
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.shared.notices import (
    Notice,
)
from benethos_officina_server.shared.projects import Project
from benethos_officina_server.shared.runs import Agent, Run


async def console_briefing(
    data: Transaction, run: Run, agent: Agent, sizes: SummarySizes, *, begins: bool
) -> ConsoleBriefing | None:
    """Return what the coordinator gets, or ``None`` for a run of another thread.

    ``begins`` says that no step of the agent is stored yet. It is told of the memory
    then alone, since a later turn does not show it. What comes up goes to the next run.
    """
    thread = await data.threads.one(run.thread_id)
    project = await data.projects.of_run(run.id)
    if thread is None or project is None or thread.kind != ThreadKind.CONSOLE:
        return None
    of_run = await data.notices.of_run(run.id)
    notices = await still_true(data, project.id, of_run)
    woken_for = [one for one in notices if one.wakes]
    told_along = [one for one in notices if not one.wakes]
    folds = run.folds_to is not None
    is_told = begins and not folds and _reads_the_project(agent)
    return ConsoleBriefing(
        place=run.place,
        conversation=await conversation_before(data, run),
        folds=folds,
        summary_size=sizes.conversation if folds else sizes.run,
        notices=write_notices(woken_for) if woken_for else None,
        other_threads=(
            write_notices(told_along, MAX_OTHER_THREADS) if told_along else None
        ),
        points=await news_of_points(data, project, run) if is_told else None,
        overview=write_overview(
            project,
            await standings(data, project),
            [] if agent.type.memory == "none" else await notes_in(data, thread.id),
        ),
        papers=project.papers,
        results=project.results,
        questions=project.questions,
    )


def _reads_the_project(agent: Agent) -> bool:
    return agent.parent_id is None and agent.type.memory == "all"


def write_overview(
    project: Project, threads: Sequence[Standing], notes: Sequence[Note]
) -> str:
    """Write what the project has, how its threads stand and which notes there are.

    Of too many threads the last ones are left out. Every note is named.
    """
    of_notes = f"Your notes, the one changed last first:\n{list_of_notes(notes)}"
    about = [about_repository(project), about_places(project)]
    before = "\n\n".join([*filter(None, about), "The threads of the project:\n"])
    room = min(_THREADS, MAX_OVERVIEW - len(of_notes) - len(before) - 2)
    return f"{before}{list_of_threads(threads, room)}\n\n{of_notes}"


# The most characters of the list of the threads.
_THREADS = 6_000


def write_notices(notices: Sequence[Notice], most: int = MAX_NOTICES) -> str:
    """Write the notices of a run in the order in which they came.

    When they have more than ``most`` characters together, each of them is shortened
    alike. The oldest are left out last.
    """
    for size in (MAX_NOTICE, 2_000, 1_000, 500, 200):
        text = "\n\n".join(write_notice(one, size) for one in notices)
        if len(text) <= most:
            return text
    left = [write_notice(one, 200) for one in notices]
    while len(text := _with_rest(left, len(notices))) > most:
        del left[0]
    return text


def _with_rest(left: list[str], count: int) -> str:
    return "\n\n".join([f"The oldest {count - len(left)} are left out.", *left])


def write_notice(notice: Notice, size: int = MAX_NOTICE) -> str:
    """Write one notice. With the given size nothing of what is stored is cut."""
    by = "you" if notice.opened_by == Author.COORDINATOR else "a person"
    finished = not notice.wakes and notice.reason == NoticeReason.FINISHED
    reason = _FINISHED_SINCE if finished else _REASONS[notice.reason]
    text = (
        f"Thread {notice.short}: {notice.thread}. Opened by {by}."
        f" {reason.format(run=notice.place)}"
    )
    if notice.text:
        text += f"\n{shortened(notice.text, size)}"
    return text


_REASONS = {
    NoticeReason.FINISHED: "It is at rest. Run {run} has finished with this answer:",
    NoticeReason.FAILED: "Its line is held, since run {run} failed:",
    NoticeReason.STOPPED: "Its line is held, since a person stopped run {run}.",
    # The text below it says whether the thread is open again.
    NoticeReason.STAYED_OUT: "Its result was taken and could not be brought into the"
    " start of new threads. This is known after run {run}:",
    # The text below it says what came of it. A request can be there all the same.
    NoticeReason.NOT_REQUESTED: "Its result was taken and was to go to the Git server"
    " of the project. This is known after run {run}:",
    NoticeReason.ASKS: "The first agent of run {run} asks and waits for an answer:",
    NoticeReason.CLOSED: "A person closed it:",
}
# A notice that waited says nothing of now. The thread can be at work again or closed.
_FINISHED_SINCE = "Run {run} has finished with this answer:"
