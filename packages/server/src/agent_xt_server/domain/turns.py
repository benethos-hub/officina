"""Begin the turns of the agents and keep their steps."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from agent_xt_common.events import AgentFailed, AgentFailedData
from agent_xt_common.texts import cut_text
from agent_xt_common.turns import (
    MAX_STEP,
    AddStep,
    BeginTurn,
    Briefing,
    NothingToDo,
    ReadSteps,
    Refused,
    StepsPage,
    StepStored,
    TurnOver,
)
from agent_xt_server.data.database import Database, Transaction
from agent_xt_server.data.records import Agent, AgentState, Run
from agent_xt_server.domain.events import set_state_of_run, store_event
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.states import MAX_LOST_TURNS, is_at_end

# The most steps in one answer. Each adds a little to the size of its message.
_PAGE = 500


class Turns:
    """Answers what a worker asks in a turn.

    ``confirm_within`` is the time in seconds after which a task that is not
    reported as in progress goes to another worker.
    """

    def __init__(
        self, database: Database, live: Live, *, confirm_within: float
    ) -> None:
        self._database = database
        self._live = live
        self._confirm_within = confirm_within

    async def begin(self, request: BeginTurn) -> Briefing | NothingToDo:
        """Begin the next turn of an agent, when its task still needs one.

        The same request gives the same turn again.
        """
        task = request.task
        async with self._database.transaction() as data:
            run = await data.runs.lock(task.run_id)
            agent = await data.agents.lock(task.agent_id)
            stored = await data.tasks.one(task.id)
            if run is None or agent is None or stored is None:
                return NothingToDo()
            if (stored.run_id, stored.agent_id) != (run.id, agent.id):
                return NothingToDo()
            if stored.ended or is_at_end(agent):
                return NothingToDo()
            if agent.turn_open and agent.turn_request == request.id:
                return await self._briefing(data, agent)
            # A turn that is still open belongs to a worker that is gone.
            lost = agent.lost_turns + 1 if agent.turn_open else 0
            answer: Briefing | NothingToDo
            if lost >= MAX_LOST_TURNS:
                run_changed = await _fail(data, run, agent)
                answer = NothingToDo()
            else:
                agent = replace(
                    agent,
                    state=AgentState.WORKING,
                    turn=agent.turn + 1,
                    turn_open=True,
                    turn_request=request.id,
                    lost_turns=lost,
                )
                await data.agents.change(agent)
                run_changed = await set_state_of_run(data, run, agent)
                answer = await self._briefing(data, agent)
        await self._live.tell(run.id, run_changed=run_changed)
        return answer

    async def add_step(self, request: AddStep) -> StepStored | TurnOver | Refused:
        """Store the next step of the newest turn of an agent.

        A step that is stored already is confirmed again.
        """
        step = request.step
        async with self._database.transaction() as data:
            agent = await data.agents.lock(request.agent_id)
            if agent is None or request.turn != agent.turn or not agent.turn_open:
                return TurnOver()
            known = await data.steps.one(agent.id, step.number)
            if known == (request.turn, step):
                return StepStored()
            if step.number != await data.steps.last_number(agent.id) + 1:
                return Refused(reason="The step does not follow the last stored one.")
            await data.steps.add(agent.id, agent.turn, step)
        return StepStored()

    async def read_steps(self, request: ReadSteps) -> StepsPage:
        """Return the steps after a number, as many as one message holds."""
        async with self._database.transaction() as data:
            steps = await data.steps.after(
                request.agent_id, request.after, limit=_PAGE, max_bytes=MAX_STEP
            )
        return StepsPage(steps=tuple(steps))

    async def _briefing(self, data: Transaction, agent: Agent) -> Briefing:
        went_on = None
        if agent.turn > 1:
            went_on = "worker_lost" if agent.lost_turns else "results"
        return Briefing.model_validate(
            {
                "turn": agent.turn,
                "went_on": went_on,
                "agent": agent.type,
                "model": agent.model,
                "task": agent.task,
                "last_step": await data.steps.last_number(agent.id),
                "last_seq": await data.events.last_number(agent.run_id, agent.id),
                "confirm_within": self._confirm_within,
            }
        )


async def _fail(data: Transaction, run: Run, agent: Agent) -> bool:
    """Let an agent fail whose workers were lost again and again."""
    seq = await data.events.last_number(run.id, agent.id) + 1
    failed = AgentFailed(
        id=uuid4(),
        run_id=run.id,
        agent_id=agent.id,
        turn=agent.turn,
        seq=seq,
        time=datetime.now(UTC),
        data=AgentFailedData(
            error="WorkerLost",
            message=cut_text(f"{MAX_LOST_TURNS} turns in a row began and never ended."),
        ),
    )
    return await store_event(data, run, agent, failed)
