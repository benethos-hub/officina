"""Take in what became of a working copy that a worker closed."""

from __future__ import annotations

from dataclasses import replace

from benethos_officina_common.messaging.events import (
    BranchLeft,
    BranchStored,
    CopyKept,
)
from benethos_officina_common.messaging.turns import CopyClosed, Noted
from benethos_officina_common.states import AgentState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.closing import close_copies
from benethos_officina_server.domain.runs.ending import add_event
from benethos_officina_server.domain.runs.line import Effect, begin_waiting, pass_on
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.results import hand_out
from benethos_officina_server.domain.runs.states import keep_branch
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.waiting import after_closing


class Closing:
    """Answers a worker that closed a copy outside of a turn."""

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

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
                # The next run does not go on from what an agent left that did
                # not finish.
                if agent.state == AgentState.FINISHED:
                    run_changed = await keep_branch(data, run, agent, request.branch)
            # The last turn can have brought them and still have left the copy.
            known = await data.events.branches_left(run_id, agent.id)
            for one in request.left:
                if one.branch not in known:
                    await add_event(data, agent, BranchLeft, one)
            if request.kept is not None:
                await add_event(data, agent, CopyKept, request.kept)
            await data.tasks.end_one(task.id)
            task_added = await close_copies(data, run_id)
            task_added |= await after_closing(data, agent)
            effect = Effect(run_changed, task_added)
            if run.project_id is not None:
                # The next run and the result of its thread can have waited for this.
                begun = await begin_waiting(
                    data, run.project_id, before_others=run.thread_id
                )
                effect = effect.with_other(Effect(others=begun)).with_other(
                    await hand_out(data, self._catalog, run.project_id)
                )
        await pass_on(effect, run_id, self._tasks, self._live)
        return Noted()
