"""Take the events of the agents in."""

from __future__ import annotations

from dataclasses import replace

from agent_xt_common.messaging.events import BranchStored, Event
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.data.storage.runs import NumberTakenError
from agent_xt_server.domain.runs.closing import close_copies
from agent_xt_server.domain.runs.ending import return_messages
from agent_xt_server.domain.runs.line import Effect, pass_on
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.runs.states import (
    agent_after,
    is_at_end,
    keep_branch,
    set_state_of_run,
)
from agent_xt_server.domain.runs.stopping import stop_below
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.tree.waiting import after_turn
from agent_xt_server.shared.records import Agent, Run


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
        await pass_on(effect, run.id, self._tasks, self._live)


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
            await return_messages(data, after)
            await stop_below(data, after)
            task_added = await close_copies(data, run.id)
        task_added |= await after_turn(data, after, event)
    left = isinstance(event, BranchStored) and await keep_branch(data, run, event.data)
    effect = await set_state_of_run(data, run, after)
    return replace(
        effect,
        run_changed=effect.run_changed or left,
        task_added=effect.task_added or task_added,
    )
