"""When an agent that waits goes on."""

from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from agent_xt_common.events import (
    AgentFailed,
    AgentFinished,
    AgentWaits,
    Event,
)
from agent_xt_common.texts import MAX_TEXT
from agent_xt_common.tree import CallOutcome
from agent_xt_server.data.database import Transaction
from agent_xt_server.data.records import Agent, AgentState, StoredCall

_CUT = "\n[The end is missing. The text was too long.]"


async def after_turn(data: Transaction, agent: Agent, event: Event) -> bool:
    """Do what follows from the last event of a turn.

    A child that ends gives its parent a result. An agent that waits goes on
    at once when every result is there already. Return whether a new task is
    stored.
    """
    match event:
        case AgentFinished(data=finished):
            text = finished.result.text
            if finished.result.cut:
                text += _CUT
            return await _give_parent(data, agent, "finished", text)
        case AgentFailed(data=failed):
            text = f"{failed.error}: {failed.message.text}"
            return await _give_parent(data, agent, "failed", text)
        case AgentWaits():
            return await _go_on_when_complete(data, agent)
    return False


async def _give_parent(
    data: Transaction, child: Agent, outcome: CallOutcome, text: str
) -> bool:
    call = await data.calls.waiting_for(child.id)
    if call is None:
        return False
    return await give_result(data, call, outcome, text)


async def give_result(
    data: Transaction, call: StoredCall, outcome: CallOutcome, text: str
) -> bool:
    """Store the result of a call. Return whether its agent goes on now."""
    await data.calls.set_result(call, outcome, shortened(text, MAX_TEXT))
    waiting = await data.agents.lock(call.agent_id)
    return waiting is not None and await _go_on_when_complete(data, waiting)


async def _go_on_when_complete(data: Transaction, agent: Agent) -> bool:
    """Store a task for the next turn when nothing is missing any more."""
    if agent.state != AgentState.WAITING:
        return False
    if any(call.outcome is None for call in await data.calls.newest(agent.id)):
        return False
    await data.agents.change(replace(agent, state=AgentState.READY))
    await data.tasks.add(uuid4(), agent.id)
    return True


def shortened(text: str, size: int) -> str:
    """Cut a text to a size. A cut text says so at its end."""
    return text if len(text) <= size else text[: size - len(_CUT)] + _CUT
