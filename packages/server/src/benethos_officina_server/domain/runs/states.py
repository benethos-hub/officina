"""The state of an agent and of its run."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import TypeGuard
from uuid import uuid4

from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentPaused,
    AgentWaits,
    BranchStored,
    BranchStoredData,
    CommandChecked,
    CommandCheckedData,
    CompactionFailed,
    Event,
    ModelResponded,
    ModelRespondedData,
    WebSearched,
    WebSearchedData,
)
from benethos_officina_common.states import AgentState, RunState, ThreadKind
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.points.handing_on import hand_on
from benethos_officina_server.domain.points.offering import offer
from benethos_officina_server.domain.runs.line import ENDS, Effect, after_end
from benethos_officina_server.domain.runs.live import Change
from benethos_officina_server.domain.runs.notices import is_at_rest, tell_of_rest
from benethos_officina_server.domain.runs.pausing import paused
from benethos_officina_server.domain.runs.results import after_run_for_result
from benethos_officina_server.domain.runs.upkeep import write_directory_when_due
from benethos_officina_server.shared.records import Agent, Run

# After so many turns in a row that began and never ended an agent fails.
MAX_LOST_TURNS = 3

_ENDS = {AgentState.FINISHED, AgentState.FAILED, AgentState.STOPPED}


def is_at_end(agent: Agent) -> bool:
    """Say whether an agent gets no further turn."""
    return agent.state in _ENDS


def has_turn(agent: Agent | None, turn: int) -> TypeGuard[Agent]:
    """Say whether a turn is the newest one of an agent and is not over."""
    return agent is not None and agent.turn == turn and agent.turn_open


def agent_after(agent: Agent, event: Event) -> Agent:
    """Return an agent as an event of its newest turn leaves it."""
    match event:
        case ModelResponded(data=data):
            return replace(
                _with_tokens(agent, data),
                context_tokens=data.input_tokens,
                context_window=data.context_window,
                compacts_at=data.compacts_at,
                paused_since=None,
            )
        case CommandChecked(data=data) | WebSearched(data=data):
            return _with_tokens(agent, data)
        case BranchStored(data=data):
            return replace(agent, branch=data.branch, commit=data.commit)
        case CompactionFailed() if agent.wish_begun:
            # A mark ends the wish with its step. One that came meanwhile stays.
            return replace(agent, wish=None, wish_begun=False)
        case AgentWaits():
            return replace(_turn_ended(agent, AgentState.WAITING), went_on="results")
        case AgentPaused():
            ended = _turn_ended(agent, AgentState.PAUSED)
            return paused(ended, datetime.now(UTC))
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


def _with_tokens(
    agent: Agent, used: ModelRespondedData | CommandCheckedData | WebSearchedData
) -> Agent:
    return replace(
        agent,
        input_tokens=agent.input_tokens + used.input_tokens,
        output_tokens=agent.output_tokens + used.output_tokens,
    )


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
    ended = replace(
        agent, state=state, turn_open=False, lost_turns=0, question=question
    )
    if state == AgentState.PAUSED:
        return ended
    return replace(ended, paused_since=None, goes_on_at=None)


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


async def set_state_of_run(
    data: Transaction, catalog: Catalog, run: Run, agent: Agent
) -> Effect:
    """Let a run follow its root agent, and the line of its thread follow the run.

    The console of the project hears of it when the thread comes to rest. The run is
    locked.
    """
    if agent.parent_id is not None:
        return Effect()
    state = state_of_run(agent)
    if state == run.state:
        return Effect()
    await data.runs.set_state(run.id, state)
    if state not in ENDS:
        return Effect(run_changed=True)
    await hand_on(data, run, agent.id, finished=state == RunState.FINISHED)
    # A run that never began was given nothing to read.
    task_added = agent.turn > 0 and await remove_files(data, agent)
    others = await after_end(data, run, state)
    effect = Effect(run_changed=True, task_added=task_added, others=others)
    # One that was taken out of the line changed nothing in its thread.
    taken_out = run.purpose is None and run.state == RunState.WAITING
    if run.purpose is not None:
        # The thread is closed. What follows is about its result alone.
        effect = effect.with_other(await after_run_for_result(data, catalog, run))
    elif not taken_out:
        rest = await tell_of_rest(data, catalog, run, state)
        effect = effect.with_other(Effect(others=rest))
    effect = effect.with_other(await _offer_at_rest(data, run))
    # What the run changed in the memory of its project counts from now on.
    due = await write_directory_when_due(data, catalog, run.project_id)
    return effect.with_other(due)


async def _offer_at_rest(data: Transaction, run: Run) -> Effect:
    """Offer the points of a thread to its project once the thread is at rest."""
    thread = None if run.thread_id is None else await data.threads.one(run.thread_id)
    project = None if thread is None else await data.projects.one(thread.project_id)
    if thread is None or project is None:
        return Effect()
    if thread.kind == ThreadKind.WORK:
        if not await is_at_rest(data, thread):
            return Effect()
        if not await offer(data, project, thread, run):
            return Effect()
    # What the coordinator marked itself is in the memory already, and the upkeep leaves
    # what it wrote there.
    return Effect(changes=(Change("memory", project_id=project.id),))


async def remove_files(data: Transaction, agent: Agent) -> bool:
    """Store a task to remove what a run was given to read, when it was.

    The agent is one of that run.
    """
    project = await data.projects.of_run(agent.run_id)
    if project is None or project.repository is None:
        return False
    await data.tasks.add(uuid4(), agent.id, "remove_reading_copy")
    return True


async def keep_branch(
    data: Transaction, run: Run, agent: Agent, stored: BranchStoredData
) -> bool:
    """Keep what a run left in the repository of its project.

    That is the first branch of the run, or the one of an agent that went on from
    there, and the branch of the thread once it moved. A branch that went into the
    copy of another agent does not count. Return whether one of them is new. The run
    and its thread are locked.
    """
    if stored.origin is not None:
        return False
    thread = stored.thread
    moved = False
    if run.thread_id is not None and thread is not None and thread.outcome == "moved":
        known = await data.threads.one(run.thread_id)
        moved = known is not None and known.branch != thread.branch
        if moved:
            await data.threads.set_branch(run.thread_id, thread.branch)
    begun_at = None if agent.workplace is None else agent.workplace.start
    if run.branch is not None and begun_at != run.commit:
        return moved
    await data.runs.set_branch(run.id, stored.branch, stored.commit)
    return True
