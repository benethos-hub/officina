"""Say what is left to say about an agent that is at its end."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast
from uuid import uuid4

from pydantic import BaseModel

from benethos_officina_common.messaging.event_data import (
    CompactionNotDoneData,
    PersonMessageData,
)
from benethos_officina_common.messaging.events import (
    CompactionNotDone,
    Event,
    EventFrame,
    MessageNotTaken,
)
from benethos_officina_common.texts import cut_text
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.runs import Agent


async def add_event(
    data: Transaction, agent: Agent, kind: type[EventFrame], content: BaseModel
) -> None:
    """Store an event of an agent that is at its end. Its run is locked.

    No worker counts the events of the agent any more.
    """
    fields: dict[str, Any] = {
        "id": uuid4(),
        "run_id": agent.run_id,
        "agent_id": agent.id,
        # An agent can be stopped before its first turn.
        "turn": max(agent.turn, 1),
        "seq": await data.events.last_number(agent.id) + 1,
        "time": datetime.now(UTC),
        "data": content,
    }
    await data.events.add(cast(Event, kind(**fields)))


async def return_what_waits(data: Transaction, agent: Agent) -> None:
    """Say what a person wrote to an agent, or asked it for, that came too late."""
    waiting = await data.person_messages.waiting(agent.id)
    for one in waiting:
        message = PersonMessageData(id=one.id, text=cut_text(one.text))
        await add_event(data, agent, MessageNotTaken, message)
    if waiting:
        ids = [one.id for one in waiting]
        await data.person_messages.end(agent.id, ids, "returned")
    if agent.wish is not None:
        content = CompactionNotDoneData(keep=agent.wish.keep)
        await add_event(data, agent, CompactionNotDone, content)
        await data.agents.change(replace(agent, wish=None, wish_begun=False))
