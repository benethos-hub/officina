"""The state of an agent and of its run."""

from __future__ import annotations

from dataclasses import replace

from agent_xt_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentWaits,
    BranchStored,
    CommandChecked,
    Event,
    ModelResponded,
)
from agent_xt_common.states import AgentState, RunState
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.domain.runs.line import ENDS, Effect, after_end
from agent_xt_server.shared.records import Agent, Run

# After so many turns in a row that began and never ended an agent fails.
MAX_LOST_TURNS = 3

_ENDS = {AgentState.FINISHED, AgentState.FAILED, AgentState.STOPPED}


def is_at_end(agent: Agent) -> bool:
    """Say whether an agent gets no further turn."""
    return agent.state in _ENDS


def agent_after(agent: Agent, event: Event) -> Agent:
    """Return an agent as an event of its newest turn leaves it."""
    match event:
        case ModelResponded(data=data) | CommandChecked(data=data):
            return replace(
                agent,
                input_tokens=agent.input_tokens + data.input_tokens,
                output_tokens=agent.output_tokens + data.output_tokens,
            )
        case BranchStored(data=data):
            return replace(agent, branch=data.branch)
        case AgentWaits():
            return replace(_turn_ended(agent, AgentState.WAITING), went_on="results")
        case AgentFailed():
            return _turn_ended(agent, AgentState.FAILED)
        case AgentFinished(data=data):
            # The worker sums these from the stored steps. An answer whose
            # event was lost with its worker is part of them. What a judge of
            # commands used is not, so the higher count is the better one.
            return replace(
                _turn_ended(agent, AgentState.FINISHED),
                input_tokens=max(agent.input_tokens, data.input_tokens),
                output_tokens=max(agent.output_tokens, data.output_tokens),
            )
        case _:
            return agent


def stopped(agent: Agent) -> Agent:
    """Return an agent as it is once it was stopped."""
    return _turn_ended(agent, AgentState.STOPPED)


def given_back(agent: Agent) -> Agent:
    """Return an agent as it is once a stopped worker gave its turn back.

    The turn was not lost, and it brought no end either. So the number of the
    lost turns in a row stays.
    """
    return replace(
        agent, state=AgentState.READY, turn_open=False, went_on="worker_stopped"
    )


def _turn_ended(agent: Agent, state: AgentState) -> Agent:
    # A question ends with its agent.
    question = None if state in _ENDS else agent.question
    return replace(agent, state=state, turn_open=False, lost_turns=0, question=question)


def state_of_run(root: Agent) -> RunState:
    """Return the state of a run, which follows from its root agent."""
    match root.state:
        case AgentState.FINISHED:
            return RunState.FINISHED
        case AgentState.FAILED:
            return RunState.FAILED
        case AgentState.STOPPED:
            return RunState.STOPPED
        case AgentState.READY if root.turn == 0:
            return RunState.OPENED
        case _:
            return RunState.RUNNING


async def set_state_of_run(data: Transaction, run: Run, agent: Agent) -> Effect:
    """Let a run follow its root agent, and the line of its thread follow the run.

    The run is locked.
    """
    if agent.parent_id is not None:
        return Effect()
    state = state_of_run(agent)
    if state == run.state:
        return Effect()
    await data.runs.set_state(run.id, state)
    next_run = await after_end(data, run, state) if state in ENDS else None
    return Effect(run_changed=True, next_run=next_run)
