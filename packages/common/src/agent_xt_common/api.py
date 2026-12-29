"""What the HTTP API of the server takes and sends.

The server and its Python client use these. The web interface generates its
types from the description that the server makes of them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, RootModel

from agent_xt_common.messaging import events
from agent_xt_common.messaging.events import Number
from agent_xt_common.states import AgentState, RunState
from agent_xt_common.texts import BoundedText, GivenId

# A field with a default is always there in what the server sends.
_SENT = ConfigDict(json_schema_serialization_defaults_required=True)


def _not_blank(text: str) -> str:
    if not text.strip():
        raise ValueError("the text is empty")
    return text


GivenText = Annotated[BoundedText, Field(min_length=1), AfterValidator(_not_blank)]


class Run(BaseModel):
    id: UUID
    task: str
    state: RunState
    opened_at: datetime


class NewRun(BaseModel):
    """What a person gives to start a run."""

    model_config = ConfigDict(extra="forbid")

    task: GivenText
    # The type of the first agent. Without it the server takes its own choice.
    type: GivenId | None = None


class Answer(BaseModel):
    """What a person answers to the question of an agent."""

    model_config = ConfigDict(extra="forbid")

    answer: GivenText


class Verdict(BaseModel):
    """What a person says about a command that waits."""

    model_config = ConfigDict(extra="forbid")

    step: Number
    call_id: GivenId
    verdict: Literal["allow", "refuse"]


class WaitingCommand(BaseModel):
    """A command that runs only when a person allows it."""

    # These two name the call. A verdict gives them back.
    step: int
    call_id: str
    command: str
    # Why the judge was unsure.
    reason: str


class Agent(BaseModel):
    id: UUID
    # The agent that spawned it. The root of a run has none.
    parent_id: UUID | None
    type: str
    # The logical name of its model.
    model: str
    task: str
    state: AgentState
    # The number of its newest turn. It is 0 before the first one.
    turn: int
    input_tokens: int
    output_tokens: int
    # What it asks the level above, until the answer is there. The question of
    # a root waits for a person.
    question: str | None
    # They wait for the verdict of a person.
    commands: list[WaitingCommand]
    # Whether it works in a working copy of its own or in that of an agent
    # above it.
    working_copy: Literal["own", "shared"] | None
    # The branch that holds the work in its own copy, once that is stored.
    branch: str | None
    created_at: datetime


class AgentChanged(BaseModel):
    """An agent is new or changed. Only the live connection sends this."""

    kind: Literal["agent_changed"] = "agent_changed"
    agent: Agent


class _Stored(BaseModel):
    model_config = _SENT

    position: int


class AgentStarted(events.AgentStarted, _Stored):
    pass


class AgentWentOn(events.AgentWentOn, _Stored):
    pass


class ModelRequested(events.ModelRequested, _Stored):
    pass


class ModelResponded(events.ModelResponded, _Stored):
    pass


class ToolCalled(events.ToolCalled, _Stored):
    pass


class ToolReturned(events.ToolReturned, _Stored):
    pass


class CommandChecked(events.CommandChecked, _Stored):
    pass


class BranchStored(events.BranchStored, _Stored):
    pass


class CopyKept(events.CopyKept, _Stored):
    pass


class AgentWaits(events.AgentWaits, _Stored):
    pass


class AgentFinished(events.AgentFinished, _Stored):
    pass


class AgentFailed(events.AgentFailed, _Stored):
    pass


StoredEvent = (
    AgentStarted
    | AgentWentOn
    | ModelRequested
    | ModelResponded
    | ToolCalled
    | ToolReturned
    | CommandChecked
    | BranchStored
    | CopyKept
    | AgentWaits
    | AgentFinished
    | AgentFailed
)


class Event(RootModel[Annotated[StoredEvent, Field(discriminator="kind")]]):
    """An event of the contract and its position on the server."""
