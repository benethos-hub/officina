"""What a call waits for, and when its agent goes on."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID, uuid4

from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentWaits,
    Event,
)
from benethos_officina_common.messaging.tree import CallOutcome, TreeCall
from benethos_officina_common.states import AgentState
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.runs.states import has_turn
from benethos_officina_server.domain.runs.work_in_copies import can_bring_work
from benethos_officina_server.domain.texts import CUT, shortened
from benethos_officina_server.shared.records import Agent, StoredCall


async def agent_at_work(data: Transaction, call: TreeCall) -> Agent | None:
    """Lock an agent and its run, when the call comes from its newest turn."""
    run_id = await data.agents.run_of(call.agent_id)
    if run_id is None:
        return None
    await data.runs.lock(run_id)
    agent = await data.agents.lock(call.agent_id)
    if not has_turn(agent, call.turn):
        return None
    return agent


async def is_known(data: Transaction, call: TreeCall) -> bool:
    return await data.calls.one(call.agent_id, call.step, call.call_id) is not None


async def after_turn(data: Transaction, agent: Agent, event: Event) -> bool:
    """Do what follows from the last event of a turn.

    A child that ends gives its parent a result, and one with a question gives
    it the question. While a copy can still bring work, the result waits until it is
    closed. Otherwise the parent would read of no branch, and it could not store its
    own work above an open copy. An agent that waits goes on at once when every
    result is there already. Return whether a new task is stored.
    """
    match event:
        case AgentFinished() | AgentFailed():
            return not can_bring_work(agent) and await _give_end(data, agent, event)
        case AgentWaits() if agent.question is not None:
            return await _give_parent(data, agent, "asks", agent.question)
        case AgentWaits():
            return await _go_on_when_complete(data, agent)
    return False


async def after_closing(data: Transaction, agent: Agent) -> bool:
    """Give the result of an agent whose copy is closed, when nobody has it yet.

    Return whether a new task is stored. One that was stopped has no result.
    """
    end = await data.events.end_of_agent(agent.run_id, agent.id)
    if not isinstance(end, AgentFinished | AgentFailed):
        return False
    return await _give_end(data, agent, end)


async def _give_end(
    data: Transaction, agent: Agent, end: AgentFinished | AgentFailed
) -> bool:
    outcome: CallOutcome = "finished"
    if isinstance(end, AgentFinished):
        text = end.data.result.text + (CUT if end.data.result.cut else "")
    else:
        outcome, text = "failed", f"{end.data.error}: {end.data.message.text}"
    if agent.branch is not None:
        # At the beginning, since the end of a long text is cut off.
        text = f"Its work is stored in the branch {agent.branch}.\n\n{text}"
    return await _give_parent(data, agent, outcome, text)


async def _give_parent(
    data: Transaction, child: Agent, outcome: CallOutcome, text: str
) -> bool:
    call = await data.calls.waiting_for(child.id)
    if call is None:
        return False
    return await give_result(data, call, outcome, text)


async def give_result(
    data: Transaction,
    call: StoredCall,
    outcome: CallOutcome,
    text: str = "",
    most: int = MAX_TEXT,
    by: UUID | None = None,
) -> bool:
    """Store the result of a call. Return whether its agent goes on now.

    A text that is longer than ``most`` is cut. ``by`` is the user, when a person gave
    the result.
    """
    await data.calls.set_result(call, outcome, shortened(text, most), by)
    waiting = await data.agents.lock(call.agent_id)
    return waiting is not None and await _go_on_when_complete(data, waiting)


async def _go_on_when_complete(data: Transaction, agent: Agent) -> bool:
    """Store a task for the next turn when nothing is missing any more."""
    if agent.state != AgentState.WAITING:
        return False
    if any(call.outcome is None for call in await data.calls.newest(agent.id)):
        return False
    await data.agents.change(replace(agent, state=AgentState.READY))
    await data.tasks.add(uuid4(), agent.id, "turn")
    return True
