"""Let the tree of a run grow."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from agent_xt_common.messages import TurnOver
from agent_xt_common.tree import Accepted, NotAllowed, SpawnAgent, TreeCall
from agent_xt_server.data.database import Database, Transaction
from agent_xt_server.data.records import Agent, AgentState, NewAgent, StoredCall
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.tasks import Tasks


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
            parent = await _agent_at_work(data, request)
            if parent is None:
                return TurnOver()
            if await _is_known(data, request):
                return Accepted()
            reason = await self._reason_against(data, parent, request.type)
            kind = self._catalog.type(request.type)
            if reason is not None or kind is None:
                return NotAllowed(reason=reason or _unknown(request.type))
            child = NewAgent(
                id=uuid4(),
                run_id=parent.run_id,
                parent_id=parent.id,
                type=kind,
                task=request.task,
            )
            await data.agents.add(child, AgentState.READY)
            await data.tasks.add(uuid4(), child.id)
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
        self, data: Transaction, parent: Agent, kind: str
    ) -> str | None:
        """Say why an agent may not spawn a child, or return ``None``."""
        if kind not in parent.type.spawns:
            allowed = ", ".join(parent.type.spawns) or "none"
            return f"You may not spawn an agent of the type {kind}. Allowed: {allowed}."
        agents = await data.agents.of_run(parent.run_id)
        if len(agents) >= self._limits.agents:
            return (
                f"The run has {len(agents)} agents, which is the limit."
                " Do the work with what you have."
            )
        if _level(parent, agents) >= self._limits.depth:
            return "The tree of agents is at its greatest depth. Do the work yourself."
        return None


async def _agent_at_work(data: Transaction, call: TreeCall) -> Agent | None:
    """Lock an agent and its run, when the call comes from its newest turn."""
    run_id = await data.agents.run_of(call.agent_id)
    if run_id is None:
        return None
    await data.runs.lock(run_id)
    agent = await data.agents.lock(call.agent_id)
    if agent is None or call.turn != agent.turn or not agent.turn_open:
        return None
    return agent


async def _is_known(data: Transaction, call: TreeCall) -> bool:
    return await data.calls.one(call.agent_id, call.step, call.call_id) is not None


def _unknown(kind: str) -> str:
    return f"There is no agent type {kind}."


def _level(agent: Agent, agents: list[Agent]) -> int:
    """Return the level of an agent in its tree. The root has the level 1."""
    parents: dict[UUID, UUID | None] = {one.id: one.parent_id for one in agents}
    level, above = 1, agent.parent_id
    while above is not None:
        level, above = level + 1, parents[above]
    return level
