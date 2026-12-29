"""Take the events of the agents in."""

from __future__ import annotations

from dataclasses import dataclass

from agent_xt_common.events import Event
from agent_xt_server.data.database import Database, Transaction
from agent_xt_server.data.records import Agent, Run
from agent_xt_server.data.runs import NumberTakenError
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.states import agent_after, is_at_end, state_of_run
from agent_xt_server.domain.stopping import stop_below
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.waiting import after_turn


class EventRefusedError(Exception):
    """An event does not fit to what is stored and never will."""


class UnknownAgentError(EventRefusedError):
    """There is no such agent in such a run."""


class TurnOverError(EventRefusedError):
    """The turn of an event has ended, or a newer one began."""


class SeqTakenError(EventRefusedError):
    """Another event of the same agent has this number already."""


class Events:
    """Stores the events and what they mean for an agent and its run."""

    def __init__(self, database: Database, live: Live, tasks: Tasks) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks

    async def take(self, event: Event) -> None:
        """Store an event and pass it on. A known event changes nothing."""
        async with self._database.transaction() as data:
            # The lock lets the events of one run in one after another. A
            # reader that saw a position never misses a lower one.
            run = await data.runs.lock(event.run_id)
            agent = await data.agents.lock(event.agent_id)
            if run is None or agent is None or agent.run_id != run.id:
                raise UnknownAgentError(str(event.agent_id))
            if await data.events.is_known(event.id):
                return
            if event.turn != agent.turn or not agent.turn_open:
                raise TurnOverError(str(event.id))
            effect = await store_event(data, run, agent, event)
        if effect.task_added:
            self._tasks.wake()
        await self._live.tell(run.id, run_changed=effect.run_changed)


@dataclass(frozen=True)
class Effect:
    """What an event changed beside its agent."""

    # The run has another state.
    run_changed: bool
    # A task for another turn is stored.
    task_added: bool


async def store_event(
    data: Transaction, run: Run, agent: Agent, event: Event
) -> Effect:
    """Store an event of the newest turn of an agent and what follows from it.

    The run and the agent are locked.
    """
    try:
        await data.events.add(event)
    except NumberTakenError:
        raise SeqTakenError(str(event.id)) from None
    after = agent_after(agent, event)
    if after != agent:
        await data.agents.change(after)
    task_added = False
    if not after.turn_open:
        await data.tasks.end(agent.id)
        if is_at_end(after):
            await stop_below(data, after)
        task_added = await after_turn(data, after, event)
    run_changed = await set_state_of_run(data, run, after)
    return Effect(run_changed, task_added)


async def set_state_of_run(data: Transaction, run: Run, agent: Agent) -> bool:
    """Let a run follow its root agent. Return whether its state changed."""
    if agent.parent_id is not None:
        return False
    state = state_of_run(agent)
    if state == run.state:
        return False
    await data.runs.set_state(run.id, state)
    return True
