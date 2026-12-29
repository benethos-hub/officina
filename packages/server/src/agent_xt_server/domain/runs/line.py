"""The line of a thread: its runs work one after another.

The threads of a project work side by side, as many as the project says.

Whoever changes the line has locked the thread. The lock of a run holds that of
its thread too, and the lock of a thread that of its project. So all that changes
the lines of a project happens one after another.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from agent_xt_common.states import HeldFor, RunState, ThreadKind
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.shared.records import Run

ENDS = frozenset({RunState.FINISHED, RunState.FAILED, RunState.STOPPED})


@dataclass(frozen=True)
class Effect:
    """What changed beside an agent."""

    # The run has another state.
    run_changed: bool = False
    # A task is stored, for another turn or to close a copy.
    task_added: bool = False
    # Runs that waited and begin now.
    begun: tuple[UUID, ...] = ()


async def after_end(data: Transaction, run: Run, state: RunState) -> tuple[UUID, ...]:
    """Let the line go on after a run, or hold it.

    ``run`` is as it was before it came to its end with ``state``. Return the runs
    that begin. That can be one of another thread that waited for its place.
    """
    # One that was taken out of the line never worked. It holds up nobody.
    if run.thread_id is None or run.state == RunState.WAITING:
        return ()
    if state != RunState.FINISHED:
        await data.threads.hold(run.thread_id, run.id, HeldFor.FAILURE)
    return await begin_waiting(data, run.project_id, before_others=run.thread_id)


async def begin_waiting(
    data: Transaction, project_id: UUID | None, before_others: UUID | None = None
) -> tuple[UUID, ...]:
    """Begin the runs of a project that wait and can begin. Return them.

    In each thread that is the first one of the line, when nothing holds the line
    and no other run of it works. The project says how many of its threads work
    side by side. Its console does not count. The run that waits longest comes
    first, but a thread that works goes on with its own line: ``before_others``.
    """
    project = None if project_id is None else await data.projects.one(project_id)
    if project is None:
        return ()
    unfinished = await data.runs.unfinished(project.id)
    busy = {one.thread_id for one in unfinished if one.state != RunState.WAITING}
    consoles, free = set[UUID | None](), set[UUID | None]()
    for thread in await data.threads.of_project(project.id):
        if thread.kind == ThreadKind.CONSOLE:
            consoles.add(thread.id)
        if not thread.held and thread.id not in busy:
            free.add(thread.id)
    room = project.threads_at_work - len(busy - consoles)
    begun = []
    for run in sorted(unfinished, key=lambda one: one.thread_id != before_others):
        if run.thread_id not in free:
            continue
        if run.thread_id not in consoles:
            if room <= 0:
                continue
            room -= 1
        free.discard(run.thread_id)
        await _begin(data, run.id)
        begun.append(run.id)
    return tuple(begun)


async def _begin(data: Transaction, run_id: UUID) -> None:
    root, *_ = await data.agents.of_run(run_id)
    await data.runs.set_state(run_id, RunState.OPENED)
    await data.tasks.add(uuid4(), root.id, "turn")


async def pass_on(effect: Effect, run_id: UUID, tasks: Tasks, live: Live) -> None:
    """Tell what is new about a run once the transaction has ended."""
    if effect.task_added:
        tasks.wake()
    await live.tell(run_id, run_changed=effect.run_changed)
    await tell_begun(effect.begun, tasks, live)


async def tell_begun(begun: tuple[UUID, ...], tasks: Tasks, live: Live) -> None:
    """Tell of runs that waited and begin now."""
    if begun:
        tasks.wake()
    for run_id in begun:
        await live.tell(run_id, run_changed=True)
