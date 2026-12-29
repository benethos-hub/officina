"""Take in what became of a working copy that a worker closed."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast
from uuid import uuid4

from pydantic import BaseModel

from agent_xt_common.messaging.events import (
    BranchStored,
    CopyKept,
    Event,
    EventFrame,
)
from agent_xt_common.messaging.turns import CopyClosed, Noted
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.runs.closing import close_copies
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.runs.states import keep_branch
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
            run = await data.runs.lock(run_id)
            run_changed = False
            agent = await data.agents.lock(request.owner)
            task = await data.tasks.one(request.task)
            if (
                run is None
                or agent is None
                or task is None
                or (task.agent_id, task.kind) != (agent.id, "close_copy")
                or task.ended
            ):
                return Noted()
            if request.branch is not None and request.branch.branch != agent.branch:
                # The last turn of the agent did not bring it.
                await _add_event(data, agent, BranchStored, request.branch)
                await data.agents.change(replace(agent, branch=request.branch.branch))
                run_changed = await keep_branch(data, run, request.branch)
            if request.kept is not None:
                await _add_event(data, agent, CopyKept, request.kept)
            await data.tasks.end_one(task.id)
            task_added = await close_copies(data, run_id)
        if task_added:
            self._tasks.wake()
        await self._live.tell(run_id, run_changed=run_changed)
        return Noted()


async def _add_event(
    data: Transaction, agent: Agent, kind: type[EventFrame], content: BaseModel
) -> None:
    """Store an event of an agent that is at its end."""
    fields: dict[str, Any] = {
        "id": uuid4(),
        "run_id": agent.run_id,
        "agent_id": agent.id,
        "turn": agent.turn,
        "seq": await data.events.last_number(agent.run_id, agent.id) + 1,
        "time": datetime.now(UTC),
        "data": content,
    }
    await data.events.add(cast(Event, kind(**fields)))
