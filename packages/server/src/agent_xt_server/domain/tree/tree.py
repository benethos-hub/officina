"""Let the tree of a run grow."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from agent_xt_common.messages import TurnOver
from agent_xt_common.messaging.tree import Accepted, NotAllowed, SpawnAgent
from agent_xt_common.states import AgentState
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.copies import NoCopyAboveError, copy_for, fitted
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.tree.waiting import agent_at_work, is_known
from agent_xt_server.shared.records import Agent, NewAgent, StoredCall


@dataclass(frozen=True)
class Limits:
    """How large the tree of one run can become."""

    agents: int
    # The levels of the tree. The root is the first one.
    depth: int


class Tree:
    """Answers what an agent asks of the tree it belongs to."""

    def __init__(
        self,
        database: Database,
        live: Live,
        tasks: Tasks,
        catalog: Catalog,
        limits: Limits,
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog
        self._limits = limits

    async def spawn(self, request: SpawnAgent) -> Accepted | NotAllowed | TurnOver:
        """Store a child and a task for its first turn."""
        async with self._database.transaction() as data:
            parent = await agent_at_work(data, request)
            if parent is None:
                return TurnOver()
            if await is_known(data, request):
                return Accepted()
            reason = await self._reason_against(data, parent, request)
            kind = self._catalog.type(request.type)
            if reason is not None or kind is None:
                return NotAllowed(reason=reason or _unknown(request.type))
            kind = fitted(kind, await data.projects.of_run(parent.run_id))
            child_id = uuid4()
            try:
                working_copy = copy_for(kind, child_id, parent)
            except NoCopyAboveError:
                return NotAllowed(reason=_no_copy(kind.name))
            child = NewAgent(
                id=child_id,
                run_id=parent.run_id,
                parent_id=parent.id,
                type=kind,
                workflow=self._catalog.workflow(request.workflow),
                check=self._catalog.check_of(kind),
                working_copy=working_copy,
                task=request.task,
            )
            await data.agents.add(child, AgentState.READY)
            await data.tasks.add(uuid4(), child.id, "turn")
            await data.calls.add(
                StoredCall(
                    agent_id=parent.id,
                    step=request.step,
                    call_id=request.call_id,
                    child_id=child.id,
                    outcome=None,
                    result=None,
                )
            )
        self._tasks.wake()
        await self._live.tell(parent.run_id, run_changed=False)
        return Accepted()

    async def _reason_against(
        self, data: Transaction, parent: Agent, request: SpawnAgent
    ) -> str | None:
        """Say why an agent may not spawn a child, or return ``None``."""
        if request.type not in parent.type.spawns:
            allowed = ", ".join(parent.type.spawns) or "none"
            return (
                f"You may not spawn an agent of the type {request.type}."
                f" Allowed: {allowed}."
            )
        if request.workflow is not None:
            workflow = self._catalog.workflow(request.workflow)
            if workflow is None:
                return f"There is no workflow {request.workflow}."
            if workflow.lead != request.type:
                return (
                    f"An agent of the type {workflow.lead} leads the workflow"
                    f" {workflow.name}."
                )
        agents = await data.agents.of_run(parent.run_id)
        if len(agents) >= self._limits.agents:
            return (
                f"The run has {len(agents)} agents, which is the limit."
                " Do the work with what you have."
            )
        if _level(parent, agents) >= self._limits.depth:
            return "The tree of agents is at its greatest depth. Do the work yourself."
        return None


def _unknown(kind: str) -> str:
    return f"There is no agent type {kind}."


def _no_copy(kind: str) -> str:
    return (
        f"An agent of the type {kind} works in the working copy of the agent that"
        " spawns it. You have none."
    )


def _level(agent: Agent, agents: list[Agent]) -> int:
    """Return the level of an agent in its tree. The root has the level 1."""
    parents: dict[UUID, UUID | None] = {one.id: one.parent_id for one in agents}
    level, above = 1, agent.parent_id
    while above is not None:
        level, above = level + 1, parents[above]
    return level
