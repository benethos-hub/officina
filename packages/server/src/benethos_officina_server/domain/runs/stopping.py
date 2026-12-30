"""Stop agents that are not at an end."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.runs.ending import return_what_waits
from benethos_officina_server.domain.runs.states import is_at_end, stopped
from benethos_officina_server.shared.records import Agent


async def stop_below(data: Transaction, agent: Agent) -> None:
    """Stop every agent below one, on all levels.

    Nobody takes their results any more. The run is locked.
    """
    agents = await data.agents.of_run(agent.run_id)
    below: set[UUID] = {agent.id}
    # A child is stored after its parent, and the oldest agent comes first.
    for one in agents:
        if one.parent_id in below:
            below.add(one.id)
    await stop_all(data, (one for one in agents if one.id in below - {agent.id}))


async def stop_all(data: Transaction, agents: Iterable[Agent]) -> None:
    """Stop those that are not at an end. They get no further turn."""
    for one in agents:
        if not is_at_end(one):
            after = stopped(one)
            await data.agents.change(after)
            await data.tasks.end(one.id)
            await return_what_waits(data, after)
