"""Start a run."""

from __future__ import annotations

from uuid import UUID, uuid4

from agent_xt_server.data.database import Database
from agent_xt_server.data.records import AgentState, NewAgent, RunState
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.tasks import Tasks

# The one type of agent there is, and the logical name of its model.
_TYPE = "reader"
_MODEL = "default"


class Runs:
    """What a person does with the runs."""

    def __init__(self, database: Database, live: Live, tasks: Tasks) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks

    async def start(self, task: str) -> UUID:
        """Store a run with its first agent and a task for a worker."""
        run_id, agent_id = uuid4(), uuid4()
        root = NewAgent(
            id=agent_id,
            run_id=run_id,
            parent_id=None,
            type=_TYPE,
            model=_MODEL,
            task=task,
        )
        async with self._database.transaction() as data:
            await data.runs.add(run_id, task, RunState.OPENED)
            await data.agents.add(root, AgentState.READY)
            await data.tasks.add(uuid4(), agent_id)
        self._tasks.wake()
        await self._live.tell(run_id, run_changed=True)
        return run_id
