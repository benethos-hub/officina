"""The line of a thread: its runs work one after another.

The threads of a project work side by side, as many as the project says. A chat belongs
to no project, and only its own line counts for it.

Whoever changes the line has locked the thread. The lock of a run holds that of
its thread too, and the lock of a thread that of its project. So all that changes
the lines of a project happens one after another.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from benethos_officina_common.states import Author, HeldFor, RunState, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.past_notices import end_without_news
from benethos_officina_server.domain.runs.work_in_copies import threads_to_wait_for
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.shared.projects import Thread
from benethos_officina_server.shared.runs import Run

# So many runs of a console begin with notices, until a person writes to it.
MAX_NOTICE_RUNS = 10

ENDS = frozenset({RunState.FINISHED, RunState.FAILED, RunState.STOPPED})


@dataclass(frozen=True)
class Effect:
    """What changed beside an agent."""

    # The run has another state.
    run_changed: bool = False
    # A task is stored, for another turn or to close a copy.
    task_added: bool = False
    # Other runs that are new, begin now or got something to read.
    others: tuple[UUID, ...] = ()
    # What else a list shows in another way now.
    changes: tuple[Change, ...] = ()
    # Agents that were stopped while a worker had them.
    stopped: tuple[UUID, ...] = ()

    def with_other(self, other: Effect) -> Effect:
        """Return what changed here and there."""
        more = tuple(one for one in other.others if one not in self.others)
        return Effect(
            self.run_changed or other.run_changed,
            self.task_added or other.task_added,
            self.others + more,
            self.changes + other.changes,
            self.stopped + other.stopped,
        )


def thread_changed(thread: Thread) -> Effect:
    """Return the effect of a thread that a list shows in another way now."""
    change = Change("thread", thread_id=thread.id, project_id=thread.project_id)
    return Effect(changes=(change,))


async def after_end(data: Transaction, run: Run, state: RunState) -> tuple[UUID, ...]:
    """Let the line go on after a run, or hold it.

    ``run`` is as it was before it came to its end with ``state``. Return the runs
    that begin. That can be one of another thread that waited for its place.
    """
    # One that was taken out of the line never worked. It holds up nobody.
    if run.state == RunState.WAITING:
        return ()
    if run.project_id is None:
        # Whoever writes into a chat wants an answer, whatever became of the last one.
        return await begin_in_chat(data, run.thread_id)
    # Nothing is lost by a run that did not fold. The next ones get every summary.
    # The same holds for one that did not bring a result in. The thread is as it was.
    counts = run.folds_to is None and run.purpose is None
    if state != RunState.FINISHED and counts:
        await data.threads.hold(run.thread_id, run.id, HeldFor.FAILURE)
    return await begin_waiting(data, run.project_id, before_others=run.thread_id)


async def begin_waiting(
    data: Transaction, project_id: UUID | None, before_others: UUID | None = None
) -> tuple[UUID, ...]:
    """Begin the runs of a project that wait and can begin.

    Return them, and a run of notices that ended here since all of them were past.

    In each thread that is the first one of the line, when nothing holds the line
    and no other run of it works. The project says how many of its threads work
    side by side. Its console and its upkeep do not count. The run that waits longest
    comes first, but a thread that works goes on with its own line: ``before_others``.
    It does so once the work of its earlier runs is stored, and keeps its place until
    then. Otherwise the next run would begin without that work.
    """
    project = None if project_id is None else await data.projects.one(project_id)
    if project is None:
        return ()
    unfinished = await data.runs.unfinished(project.id)
    busy = {one.thread_id for one in unfinished if one.state != RunState.WAITING}
    threads = {one.id: one for one in await data.threads.of_project(project.id)}
    consoles = {id for id, one in threads.items() if one.kind == ThreadKind.CONSOLE}
    work = {id for id, one in threads.items() if one.kind == ThreadKind.WORK}
    firsts = [
        (threads[one.thread_id], one)
        for one in _first_of_each_line(unfinished)
        if not threads[one.thread_id].held
    ]
    if firsts:
        # Whoever closes the last copy of such a thread asks here again.
        unstored = await threads_to_wait_for(data, project.id)
        busy |= unstored & {thread.id for thread, _ in firsts}
    room = project.threads_at_work - len(busy & work)
    begun = []
    for thread, run in sorted(firsts, key=lambda one: one[0].id != before_others):
        if thread.id in busy or (thread.id not in consoles and room <= 0):
            continue
        by_notice = thread.id in consoles and run.entered_by == Author.SERVER
        if by_notice and await end_without_news(data, project.id, run):
            begun.append(run.id)
            continue
        if by_notice and not await _may_begin(data, thread, run):
            continue
        room -= thread.id not in consoles
        await _begin(data, run.id)
        if thread.id in consoles and run.folds_to is None:
            # It learns what happened in other threads since the run before.
            await data.notices.give_waiting(project.id, run.id)
        begun.append(run.id)
    return tuple(begun)


async def begin_in_chat(data: Transaction, chat_id: UUID) -> tuple[UUID, ...]:
    """Begin the first run that waits in a locked chat, when no other one works."""
    unfinished = await data.runs.unfinished_in([chat_id])
    if not unfinished or any(one.state != RunState.WAITING for one in unfinished):
        return ()
    await _begin(data, unfinished[0].id)
    return (unfinished[0].id,)


def _first_of_each_line(unfinished: list[Run]) -> list[Run]:
    """Return the first run that waits in each thread, in the order of the list."""
    firsts: dict[UUID, Run] = {}
    for run in sorted(unfinished, key=lambda one: one.place):
        if run.state == RunState.WAITING:
            firsts.setdefault(run.thread_id, run)
    return [one for one in unfinished if firsts.get(one.thread_id) == one]


async def place_for_text(data: Transaction, console: UUID) -> int:
    """Make room in the line of a console for a text of a person. Return its place.

    It goes before the notices that wait. They move to the end, so that the record of
    their run holds the text.
    """
    line = await data.runs.of_thread(console)
    end = len(line) + 1
    for index, notices in enumerate(line):
        if notices.state == RunState.WAITING and notices.entered_by == Author.SERVER:
            await data.runs.set_place(notices.id, end)
            for place, behind in enumerate(line[index + 1 :], start=index + 1):
                await data.runs.set_place(behind.id, place)
            return end - 1
    return end


async def _may_begin(data: Transaction, thread: Thread, run: Run) -> bool:
    """Count a run that notices begin, or hold the console when it is one too many.

    A notice can lead to a task, and the end of that task to a notice. A text of a
    person or a release sets the count back. So does a notice on a thread that a person
    closed.
    """
    if thread.notice_runs < MAX_NOTICE_RUNS:
        await data.threads.count_notice_run(thread.id)
        return True
    before = [one for one in await data.runs.of_thread(thread.id) if one.state in ENDS]
    await data.threads.hold(thread.id, before[-1].id, HeldFor.NOTICES)
    return False


async def _begin(data: Transaction, run_id: UUID) -> None:
    root, *_ = await data.agents.of_run(run_id)
    await data.runs.set_state(run_id, RunState.OPENED)
    await data.tasks.add(uuid4(), root.id, "turn")


async def pass_on(effect: Effect, run_id: UUID, tasks: Tasks, live: Live) -> None:
    """Tell what is new about a run once the transaction has ended."""
    await live.tell(run_id, run_changed=effect.run_changed)
    await pass_on_the_rest(effect, tasks, live)


async def pass_on_the_rest(effect: Effect, tasks: Tasks, live: Live) -> None:
    """Do the same for what changed beside a run."""
    await tasks.tell_stopped(effect.stopped)
    if effect.task_added:
        tasks.wake()
    for change in effect.changes:
        live.put(change)
    await tell_others(effect.others, tasks, live)


async def tell_others(others: tuple[UUID, ...], tasks: Tasks, live: Live) -> None:
    """Tell of runs that are new, begin now or got something to read."""
    if others:
        tasks.wake()
    for run_id in others:
        await live.tell(run_id, run_changed=True)
