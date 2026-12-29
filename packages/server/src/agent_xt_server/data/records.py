"""What is stored, as the other layers see it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from agent_xt_common.agent_types import AgentType
from agent_xt_common.events import Event
from agent_xt_common.workflows import Workflow


class RunState(StrEnum):
    OPENED = "opened"
    RUNNING = "running"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"


class AgentState(StrEnum):
    # A task for its next turn lies ready for a worker.
    READY = "ready"
    WORKING = "working"
    WAITING = "waiting"
    FINISHED = "finished"
    FAILED = "failed"
    STOPPED = "stopped"


@dataclass(frozen=True)
class Run:
    id: UUID
    task: str
    state: RunState
    opened_at: datetime


@dataclass(frozen=True)
class NewAgent:
    """An agent that is not stored yet."""

    id: UUID
    run_id: UUID
    parent_id: UUID | None
    type: AgentType
    # The workflow that it leads.
    workflow: Workflow | None
    task: str


@dataclass(frozen=True)
class Agent(NewAgent):
    created_at: datetime
    state: AgentState
    # The number of the newest turn and whether it is still going on.
    turn: int
    turn_open: bool
    # The id of the request that began the newest turn.
    turn_request: UUID | None
    # How many turns in a row began and never ended.
    lost_turns: int
    input_tokens: int
    output_tokens: int
    # What it asks the level above, until the answer is there.
    question: str | None


@dataclass(frozen=True)
class StoredTask:
    """A task for the next turn of an agent."""

    id: UUID
    run_id: UUID
    agent_id: UUID
    # A turn that it began has ended, or none is needed any more.
    ended: bool


@dataclass(frozen=True)
class StoredCall:
    """A call of a tool that waits for something outside the turn."""

    # The agent that waits, the step with the answer of its model, and the id.
    agent_id: UUID
    step: int
    call_id: str
    # The child that it waits for. A question waits for the level above.
    child_id: UUID | None
    # Both are missing until the result is there.
    outcome: str | None
    result: str | None


@dataclass(frozen=True)
class StoredEvent:
    """An event and its place in the order in which the server stored them."""

    position: int
    event: Event
