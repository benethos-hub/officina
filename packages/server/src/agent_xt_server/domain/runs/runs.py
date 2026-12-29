"""Start a run and stop it."""

from __future__ import annotations

from uuid import UUID, uuid4

from agent_xt_common.states import AgentState, RunState
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.copies import copy_for
from agent_xt_server.domain.runs.closing import close_copies
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.runs.reading import UnknownRunError
from agent_xt_server.domain.runs.states import set_state_of_run
from agent_xt_server.domain.runs.stopping import stop_all
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.shared.records import NewAgent


class UnknownTypeError(Exception):
    """There is no agent type with this name."""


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
        """Store a run with its first agent and a task for a worker.

        The first agent has the type for that, unless ``kind`` names another
        one. Raise ``UnknownTypeError`` when there is no such type, and
        ``NoCopyAboveError`` when its agents work in the copy of a parent.
        """
        root_type = self._catalog.root if kind is None else self._catalog.type(kind)
        if root_type is None:
            raise UnknownTypeError(str(kind))
        run_id, agent_id = uuid4(), uuid4()
        root = NewAgent(
            id=agent_id,
            run_id=run_id,
            parent_id=None,
            type=root_type,
            workflow=None,
            check=self._catalog.check_of(root_type),
            working_copy=copy_for(root_type, agent_id, None),
            task=task,
        )
        async with self._database.transaction() as data:
            await data.runs.add(run_id, task, RunState.OPENED)
            await data.agents.add(root, AgentState.READY)
            await data.tasks.add(uuid4(), agent_id, "turn")
        self._tasks.wake()
        await self._live.tell(run_id, run_changed=True)
        return run_id

    async def stop(self, run_id: UUID) -> None:
        """Stop every agent of a run that is not at an end.

        A run that has ended stays as it is. Raise ``UnknownRunError`` when
        there is no such run.
        """
        async with self._database.transaction() as data:
            run = await data.runs.lock(run_id)
            if run is None:
                raise UnknownRunError(str(run_id))
            await stop_all(data, await data.agents.of_run(run_id))
            root, *_ = await data.agents.of_run(run_id)
            run_changed = await set_state_of_run(data, run, root)
            task_added = await close_copies(data, run_id)
        if task_added:
            self._tasks.wake()
        await self._live.tell(run_id, run_changed=run_changed)
