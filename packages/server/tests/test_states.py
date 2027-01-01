"""The state of an agent follows its events, and that of a run its root."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.event_data import (
    AgentFailedData,
    AgentFinishedData,
    AgentWaitsData,
    BranchStoredData,
    CommandCheckedData,
    ModelRespondedData,
    ToolCalledData,
    WaitingCall,
    WebSearchedData,
)
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentWaits,
    BranchStored,
    CommandChecked,
    Event,
    ModelResponded,
    ToolCalled,
    WebSearched,
)
from benethos_officina_common.states import AgentState, RunState
from benethos_officina_common.texts import cut_text
from benethos_officina_server.domain.runs.states import (
    agent_after,
    is_at_end,
    state_of_run,
)
from benethos_officina_server.shared.runs import Agent
from given_messages import given

AGENT = Agent(
    id=uuid4(),
    run_id=uuid4(),
    parent_id=None,
    type=given(
        AgentType,
        name="reader",
        description="Reads files.",
        model="default",
        tools=("read_file",),
        spawns=(),
        instructions="Read what the task needs.",
    ),
    task="a task",
    created_at=datetime.now(UTC),
    state=AgentState.WORKING,
    turn=3,
    turn_request=uuid4(),
    lost_turns=2,
    went_on="worker_lost",
    input_tokens=10,
    output_tokens=1,
    context_tokens=9,
    context_window=None,
    compacts_at=None,
    wish=None,
    wish_begun=False,
    question=None,
    workflow=None,
    check=None,
    workplace=None,
    branch=None,
    commit=None,
)
FRAME: dict[str, Any] = {
    "id": uuid4(),
    "run_id": AGENT.run_id,
    "agent_id": AGENT.id,
    "turn": 3,
    "seq": 1,
    "time": datetime.now(UTC),
}
TEXT = cut_text("a text")
CALLED = ToolCalled(
    **FRAME, data=ToolCalledData(call_id="1", tool="read_file", arguments=TEXT)
)
RESPONDED = ModelResponded(
    **FRAME,
    data=ModelRespondedData(
        text=TEXT,
        tools=(),
        tools_cut=False,
        input_tokens=5,
        output_tokens=2,
        cache_read_tokens=3,
        cache_write_tokens=1,
        thinking_tokens=1,
        context_window=100,
        compacts_at=80,
    ),
)
WAITS = AgentWaits(
    **FRAME,
    data=AgentWaitsData(
        calls=(WaitingCall(call_id="1", tool="ask", waits_for="result"),)
    ),
)
FINISHED = AgentFinished(
    **FRAME,
    data=AgentFinishedData(result=TEXT, requests=4, input_tokens=40, output_tokens=7),
)
FAILED = AgentFailed(**FRAME, data=AgentFailedData(error="Error", message=TEXT))


def test_most_events_change_nothing() -> None:
    assert agent_after(AGENT, CALLED) == AGENT


def test_a_stored_branch_stays_with_its_agent() -> None:
    data = BranchStoredData(branch="work", commit="0a" * 20, origin=None, thread=None)
    after = agent_after(AGENT, BranchStored(**FRAME, data=data))
    assert after == replace(AGENT, branch="work", commit="0a" * 20)


def test_an_answer_of_the_model_adds_its_tokens() -> None:
    after = agent_after(AGENT, RESPONDED)
    # The context holds what the newest request sent, not the sum.
    context = {"context_tokens": 5, "context_window": 100, "compacts_at": 80}
    assert after == replace(AGENT, input_tokens=15, output_tokens=3, **context)


def test_the_tokens_of_a_judge_stay_in_the_total() -> None:
    judged = CommandCheckedData(
        call_id="1",
        stage="judge",
        verdict="allow",
        reason=TEXT,
        input_tokens=50,
        output_tokens=2,
    )
    after = agent_after(AGENT, CommandChecked(**FRAME, data=judged))
    assert after == replace(AGENT, input_tokens=60, output_tokens=3)
    # The worker sums the answers of the agent alone.
    after = agent_after(after, FINISHED)
    assert (after.input_tokens, after.output_tokens) == (60, 7)


def test_the_tokens_of_a_search_stay_in_the_total() -> None:
    searched = WebSearchedData(
        call_id="1",
        question=TEXT,
        queries=(),
        pages=(),
        input_tokens=50,
        output_tokens=2,
    )
    after = agent_after(AGENT, WebSearched(**FRAME, data=searched))
    assert after == replace(AGENT, input_tokens=60, output_tokens=3)


@pytest.mark.parametrize(
    ("event", "state", "tokens"),
    [
        (WAITS, AgentState.WAITING, (10, 1)),
        (FAILED, AgentState.FAILED, (10, 1)),
        # The totals of the worker count, since an event can be lost.
        (FINISHED, AgentState.FINISHED, (40, 7)),
    ],
    ids=["waits", "failed", "finished"],
)
def test_three_events_end_the_turn(
    event: Event, state: AgentState, tokens: tuple[int, int]
) -> None:
    after = agent_after(AGENT, event)
    assert (after.state, after.turn) == (state, 3)
    assert after.lost_turns == 0
    assert (after.input_tokens, after.output_tokens) == tokens
    assert is_at_end(after) is (state != AgentState.WAITING)


@pytest.mark.parametrize(
    ("state", "turn", "expected"),
    [
        (AgentState.READY, 0, RunState.OPENED),
        (AgentState.READY, 1, RunState.RUNNING),
        (AgentState.WORKING, 1, RunState.RUNNING),
        (AgentState.WAITING, 1, RunState.RUNNING),
        (AgentState.FINISHED, 1, RunState.FINISHED),
        (AgentState.FAILED, 1, RunState.FAILED),
    ],
)
def test_the_state_of_a_run_is_that_of_its_root(
    state: AgentState, turn: int, expected: RunState
) -> None:
    assert state_of_run(replace(AGENT, state=state, turn=turn)) == expected
