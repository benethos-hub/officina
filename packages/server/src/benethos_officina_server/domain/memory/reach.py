"""How far an agent reads in the memory.

Its place in the tree and its type decide. An agent names no level that it is not below.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from uuid import UUID

from benethos_officina_common.states import PointLevel, PointState, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.memory import Point
from benethos_officina_server.shared.projects import Project
from benethos_officina_server.shared.runs import Agent


@dataclass(frozen=True)
class Reach:
    """Whose points an agent reads."""

    agent_id: UUID
    # The agents above it, the nearest first, then the thread and the project. What its
    # type does not read is missing.
    agents_above: tuple[UUID, ...]
    thread_id: UUID | None
    project_id: UUID | None
    # The agents that it spawned.
    children: tuple[UUID, ...]
    # Whether it works in the console. It then reads what threads offer to the project.
    console: bool = False
    # The console whose notes it reads and changes. Only the coordinator has one.
    notes_in: UUID | None = None

    def holds(self, point: Point) -> bool:
        """Say whether a point lies in a level that the agent reads.

        Of its own points it reads those too that it took back.
        """
        if point.level == PointLevel.AGENT and point.agent_id == self.agent_id:
            return True
        if point.is_note:
            return self.notes_in == point.thread_id and self.counts(point)
        return self.counts(point) and (
            self.is_above(point) or point.agent_id in self.children
        )

    def counts(self, point: Point) -> bool:
        """Say whether a point is in use, or is offered to the one who decides on it."""
        return point.state == PointState.IN_USE or (
            self.console and point.state == PointState.OFFERED
        )

    def is_above(self, point: Point) -> bool:
        """Say whether a point belongs to a level above that the agent reads.

        A note belongs to the coordinator itself.
        """
        match point.level:
            case PointLevel.AGENT:
                return point.agent_id in self.agents_above
            case PointLevel.THREAD:
                is_here = point.thread_id == self.thread_id
                return self.thread_id is not None and is_here and not point.is_note
            case PointLevel.PROJECT:
                return (
                    self.project_id is not None and point.project_id == self.project_id
                )


async def console_of(data: Transaction, agent: Agent) -> Project | None:
    """Return the project in whose console an agent works, if it does."""
    run = await data.runs.one(agent.run_id)
    if run is None:
        return None
    thread = await data.threads.one(run.thread_id)
    if thread is None or thread.kind != ThreadKind.CONSOLE:
        return None
    return await data.projects.one(thread.project_id)


async def console_for_notes(data: Transaction, agent: Agent) -> UUID | None:
    """Return the console whose notes an agent keeps, if it is the coordinator there.

    An agent that the coordinator spawned does not get at them.
    """
    if agent.parent_id is not None or agent.type.memory == "none":
        return None
    if await console_of(data, agent) is None:
        return None
    run = await data.runs.one(agent.run_id)
    return None if run is None else run.thread_id


async def reach_of(data: Transaction, agent: Agent) -> Reach:
    """Return how far an agent reads."""
    reach = await _reach_of_type(data, agent)
    return replace(reach, notes_in=await console_for_notes(data, agent))


async def _reach_of_type(data: Transaction, agent: Agent) -> Reach:
    of_run = {one.id: one for one in await data.agents.of_run(agent.run_id)}
    children = tuple(one.id for one in of_run.values() if one.parent_id == agent.id)
    above, parent = [], agent.parent_id
    while parent is not None:
        above.append(parent)
        parent = of_run[parent].parent_id
    run = await data.runs.one(agent.run_id)
    thread_id = None if run is None else run.thread_id
    project_id = None if run is None else run.project_id
    match agent.type.memory:
        case "all":
            console = await console_of(data, agent) is not None
            return Reach(
                agent.id, tuple(above), thread_id, project_id, children, console
            )
        case "parent" if above:
            return Reach(agent.id, (above[0],), None, None, children)
        case "parent":
            # The level above the first agent of a run is the thread.
            return Reach(agent.id, (), thread_id, None, children)
        case _:
            return Reach(agent.id, (), None, None, children)


async def readable(data: Transaction, reach: Reach, number: int) -> Point | None:
    """Return a point that an agent may read, or ``None``.

    The point lies in a level that the agent reads. Or references lead to it from a
    point in use of such a level, through the archives. A number alone opens nothing.
    """
    point = await data.points.one(number)
    if point is None or reach.holds(point):
        return point
    seen, found = {point.id}, [point]
    while found:
        above = await data.points.made_from([one.id for one in found])
        if any(reach.counts(one) and reach.holds(one) for one in above):
            return point
        found = [one for one in above if one.id not in seen]
        seen |= {one.id for one in found}
    return None
