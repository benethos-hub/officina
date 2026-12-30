"""Take in what became of a working copy that a worker closed."""

from __future__ import annotations

from dataclasses import replace

from agent_xt_common.messaging.events import (
    BranchStored,
    CopyKept,
)
from agent_xt_common.messaging.turns import CopyClosed, Noted
from agent_xt_common.states import AgentState
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.projects.results import (
    HandedOut,
    hand_out,
    tell_settled,
)
from agent_xt_server.domain.runs.closing import close_copies
from agent_xt_server.domain.runs.ending import add_event
from agent_xt_server.domain.runs.live import Live
from agent_xt_server.domain.runs.states import keep_branch
from agent_xt_server.domain.tasks import Tasks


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
                await add_event(data, agent, BranchStored, request.branch)
                agent = replace(
                    agent, branch=request.branch.branch, commit=request.branch.commit
                )
                await data.agents.change(agent)
                # The next run can have begun by now. It does not go on from
                # what an agent left that did not finish.
                if agent.state == AgentState.FINISHED:
                    run_changed = await keep_branch(data, run, agent, request.branch)
            if request.kept is not None:
                await add_event(data, agent, CopyKept, request.kept)
            await data.tasks.end_one(task.id)
            task_added = await close_copies(data, run_id)
            # The result of its thread can have waited for this copy.
            handed_out = HandedOut()
            if run.project_id is not None:
                handed_out = await hand_out(data, run.project_id)
        if task_added or handed_out.task_added:
            self._tasks.wake()
        if run.project_id is not None:
            tell_settled(self._live, run.project_id, handed_out)
        await self._live.tell(run_id, run_changed=run_changed)
        return Noted()
