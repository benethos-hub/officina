"""The line of a thread: its runs work one after another.

Whoever changes the line has locked the thread. The lock of a run holds that of
its thread too, and the lock of a thread that of its project. So all that changes
the lines of a project happens one after another.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from agent_xt_common.states import HeldFor, RunState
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
    # The run behind it in the line, which begins now.
    next_run: UUID | None = None


async def after_end(data: Transaction, run: Run, state: RunState) -> UUID | None:
    """Let the line go on after a run, or hold it.

    ``run`` is as it was before it came to its end with ``state``. Return the run
    that begins.
    """
    # One that was taken out of the line never worked. It holds up nobody.
    if run.thread_id is None or run.state == RunState.WAITING:
        return None
    if state == RunState.FINISHED:
        return await begin_next(data, run.thread_id)
    await data.threads.hold(run.thread_id, run.id, HeldFor.FAILURE)
    return None


async def begin_next(data: Transaction, thread_id: UUID) -> UUID | None:
    """Begin the first run of a thread that waits, when there is one."""
    waiting = [
        one
        for one in await data.runs.of_thread(thread_id)
        if one.state == RunState.WAITING
    ]
    if not waiting:
        return None
    run_id = waiting[0].id
    root, *_ = await data.agents.of_run(run_id)
    await data.runs.set_state(run_id, RunState.OPENED)
    await data.tasks.add(uuid4(), root.id, "turn")
    return run_id


async def pass_on(effect: Effect, run_id: UUID, tasks: Tasks, live: Live) -> None:
    """Tell what is new about a run once the transaction has ended."""
    if effect.task_added or effect.next_run is not None:
        tasks.wake()
    await live.tell(run_id, run_changed=effect.run_changed)
    if effect.next_run is not None:
        await live.tell(effect.next_run, run_changed=True)
