"""How far an agent reads in the memory.

Its place in the tree and its type decide. An agent names no level that it is not below.
"""

from __future__ import annotations

from agent_xt_common.states import PointState
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.shared.memory import Point
from agent_xt_server.shared.records import Agent


async def points_above(data: Transaction, agent: Agent) -> list[Point]:
    """Return the points in use of every level above an agent that it reads.

    The nearest level comes first.
    """
    points = []
    for level in await _levels_above(data, agent):
        points += [one for one in level if one.state == PointState.IN_USE]
    return points


async def _levels_above(data: Transaction, agent: Agent) -> list[list[Point]]:
    if agent.type.memory not in {"all", "parent"}:
        return []
    levels = []
    parent = agent.parent_id
    while parent is not None:
        levels.append(await data.points.of_agent(parent))
        above = await data.agents.one(parent)
        parent = None if above is None else above.parent_id
    run = await data.runs.one(agent.run_id)
    if run is not None and run.thread_id is not None:
        levels.append(await data.points.of_thread(run.thread_id))
    if run is not None and run.project_id is not None:
        levels.append(await data.points.of_project(run.project_id))
    # For the first agent of a run the level above is the thread.
    return levels[:1] if agent.type.memory == "parent" else levels
