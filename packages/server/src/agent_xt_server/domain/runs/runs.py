"""Start a run, stop it and take it out of its line."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID, uuid4

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.states import AgentState, RunState
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.copies import copy_for, fitted
from agent_xt_server.domain.runs.closing import close_copies
from agent_xt_server.domain.runs.line import Effect, pass_on
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.runs.reading import UnknownRunError
from agent_xt_server.domain.runs.states import set_state_of_run
from agent_xt_server.domain.runs.stopping import stop_all
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.shared.records import NewAgent, NewRun, Project


class UnknownTypeError(Exception):
    """There is no agent type with this name."""


class NotWaitingError(Exception):
    """The run does not wait in a line. It has begun, or it is out of it."""


class Runs:
    """What a person does with the runs."""

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def start(self, task: str, kind: str | None = None) -> UUID:
        """Start a run that belongs to no thread and return its id.

        Raise what ``first_type`` and ``first_agent`` raise.
        """
        run_id = uuid4()
        root = first_agent(self._catalog, run_id, task, first_type(self._catalog, kind))
        async with self._database.transaction() as data:
            await add_run(
                data, NewRun(id=run_id, task=task, state=RunState.OPENED), root
            )
        effect = Effect(run_changed=True, task_added=True)
        await pass_on(effect, run_id, self._tasks, self._live)
        return run_id

    async def stop(self, run_id: UUID) -> None:
        """Stop every agent of a run that is not at an end.

        A run that has ended stays as it is. Raise ``UnknownRunError`` when
        there is no such run.
        """
        await self._stop(run_id, only_waiting=False)

    async def take_out(self, run_id: UUID) -> None:
        """Take a run out of the line of its thread before it begins.

        Raise ``NotWaitingError`` when it does not wait, and ``UnknownRunError``
        when there is no such run.
        """
        await self._stop(run_id, only_waiting=True)

    async def _stop(self, run_id: UUID, *, only_waiting: bool) -> None:
        async with self._database.transaction() as data:
            run = await data.runs.lock(run_id)
            if run is None:
                raise UnknownRunError(str(run_id))
            if only_waiting and run.state != RunState.WAITING:
                raise NotWaitingError(str(run_id))
            await stop_all(data, await data.agents.of_run(run_id))
            root, *_ = await data.agents.of_run(run_id)
            effect = await set_state_of_run(data, run, root)
            task_added = await close_copies(data, run_id)
        effect = replace(effect, task_added=effect.task_added or task_added)
        await pass_on(effect, run_id, self._tasks, self._live)


def first_type(
    catalog: Catalog, name: str | None, project: Project | None = None
) -> AgentType:
    """Return the type of the first agent of a run.

    Without a name it is the type for that. Raise ``UnknownTypeError`` when there
    is no such type.
    """
    root_type = catalog.root if name is None else catalog.type(name)
    if root_type is None:
        raise UnknownTypeError(str(name))
    return fitted(root_type, project)


def first_agent(
    catalog: Catalog, run_id: UUID, task: str, root_type: AgentType
) -> NewAgent:
    """Return the first agent of a new run.

    Raise ``NoCopyAboveError`` when agents of its type work in the copy of a
    parent.
    """
    agent_id = uuid4()
    return NewAgent(
        id=agent_id,
        run_id=run_id,
        parent_id=None,
        type=root_type,
        workflow=None,
        check=catalog.check_of(root_type),
        working_copy=copy_for(root_type, agent_id, None),
        task=task,
    )


async def add_run(data: Transaction, run: NewRun, root: NewAgent) -> None:
    """Store a run with its first agent. One that does not wait gets a worker."""
    await data.runs.add(run)
    await data.agents.add(root, AgentState.READY)
    if run.state != RunState.WAITING:
        await data.tasks.add(uuid4(), root.id, "turn")
