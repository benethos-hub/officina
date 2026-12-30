"""Let the tree of a run grow."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.tree import Accepted, NotAllowed, SpawnAgent
from benethos_officina_common.states import AgentState
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.copies import (
    NoWorkplaceAboveError,
    fitted,
    has_repository,
    workplace_for,
)
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.states import is_at_end
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.waiting import agent_at_work, is_known
from benethos_officina_server.shared.records import Agent, NewAgent, StoredCall


@dataclass(frozen=True)
class Limits:
    """How large the tree of one run can become."""

    agents: int
    # The levels of the tree. The root is the first one.
    depth: int


class NoWorkError(Exception):
    """A child cannot begin with the work of the agent that was named."""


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
            project = await data.projects.of_run(parent.run_id)
            kind = fitted(kind, project)
            child_id = uuid4()
            try:
                start = await _start_of(data, parent, kind, request.begins_from)
                workplace = workplace_for(
                    kind, child_id, parent, start, has_copy=has_repository(project)
                )
            except NoWorkError as error:
                return NotAllowed(reason=str(error))
            except NoWorkplaceAboveError:
                return NotAllowed(reason=_no_workplace(kind.name))
            child = NewAgent(
                id=child_id,
                run_id=parent.run_id,
                parent_id=parent.id,
                type=kind,
                workflow=self._catalog.workflow(request.workflow),
                check=self._catalog.check_of(kind),
                workplace=workplace,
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


async def _start_of(
    data: Transaction, parent: Agent, kind: AgentType, begins_from: UUID | None
) -> str | None:
    """Return the last commit of the agent whose work a child is to go on with.

    Return ``None`` when none is named. Raise ``NoWorkError`` with the reason for the
    model when it cannot.
    """
    if begins_from is None:
        return None
    one = await data.agents.one(begins_from)
    if one is None or one.run_id != parent.run_id:
        raise NoWorkError(f"There is no agent {begins_from} in this run.")
    if kind.workplace != "own":
        raise NoWorkError(
            f"An agent of the type {kind.name} gets no workplace of its own, so it"
            " cannot begin with the work of another one."
        )
    if not is_at_end(one):
        raise NoWorkError(
            f"The agent {one.id} has not finished. Wait for its result first."
        )
    if one.commit is None or one.workplace is None:
        raise NoWorkError(f"The agent {one.id} left no work in a branch.")
    if one.workplace.origin is not None or parent.workplace is not None:
        raise NoWorkError(
            f"The work of the agent {one.id} cannot be named here. An agent with a"
            " working copy passes on what that copy holds."
        )
    return one.commit


def _unknown(kind: str) -> str:
    return f"There is no agent type {kind}."


def _no_workplace(kind: str) -> str:
    return (
        f"An agent of the type {kind} works in the workplace of the agent that"
        " spawns it. You have none."
    )


def _level(agent: Agent, agents: list[Agent]) -> int:
    """Return the level of an agent in its tree. The root has the level 1."""
    parents: dict[UUID, UUID | None] = {one.id: one.parent_id for one in agents}
    level, above = 1, agent.parent_id
    while above is not None:
        level, above = level + 1, parents[above]
    return level
