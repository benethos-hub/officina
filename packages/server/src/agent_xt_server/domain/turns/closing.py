"""Take in what became of a working copy that a worker closed."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from agent_xt_common.messaging.events import BranchStored, BranchStoredData
from agent_xt_common.messaging.turns import CopyClosed, Noted
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.runs.closing import close_copies
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.shared.records import Agent


class Closing:
    """Answers a worker that closed a copy outside of a turn."""

    def __init__(self, database: Database, live: Live, tasks: Tasks) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks

    async def closed(self, request: CopyClosed) -> Noted:
        """Store the branch and let the next copy be closed. Twice does no harm."""
        async with self._database.transaction() as data:
            run_id = await data.agents.run_of(request.owner)
            if run_id is None:
                return Noted()
            await data.runs.lock(run_id)
            agent = await data.agents.lock(request.owner)
            task = await data.tasks.one(request.task)
            if (
                agent is None
                or task is None
                or (task.agent_id, task.kind) != (agent.id, "close_copy")
                or task.ended
            ):
                return Noted()
            if request.branch is not None and request.branch.branch != agent.branch:
                await _store_branch(data, agent, request.branch)
            await data.tasks.end_one(task.id)
            task_added = await close_copies(data, run_id)
        if task_added:
            self._tasks.wake()
        await self._live.tell(run_id, run_changed=False)
        return Noted()


async def _store_branch(
    data: Transaction, agent: Agent, branch: BranchStoredData
) -> None:
    """Store the event that the last turn of the agent did not bring."""
    event = BranchStored(
        id=uuid4(),
        run_id=agent.run_id,
        agent_id=agent.id,
        turn=agent.turn,
        seq=await data.events.last_number(agent.run_id, agent.id) + 1,
        time=datetime.now(UTC),
        data=branch,
    )
    await data.events.add(event)
    await data.agents.change(replace(agent, branch=branch.branch))
