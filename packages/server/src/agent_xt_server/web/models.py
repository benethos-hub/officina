"""What the API sends. The web interface generates its types from these."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, RootModel

from agent_xt_common import events
from agent_xt_common.texts import BoundedText, GivenId
from agent_xt_server.domain import reading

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
    state: reading.RunState
    opened_at: datetime

    @classmethod
    def of(cls, run: reading.Run) -> Run:
        return cls(id=run.id, task=run.task, state=run.state, opened_at=run.opened_at)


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


class Agent(BaseModel):
    id: UUID
    # The agent that spawned it. The root of a run has none.
    parent_id: UUID | None
    type: str
    # The logical name of its model.
    model: str
    task: str
    state: reading.AgentState
    # The number of its newest turn. It is 0 before the first one.
    turn: int
    input_tokens: int
    output_tokens: int
    # What it asks the level above, until the answer is there. The question of
    # a root waits for a person.
    question: str | None
    created_at: datetime

    @classmethod
    def of(cls, agent: reading.Agent) -> Agent:
        return cls(
            id=agent.id,
            parent_id=agent.parent_id,
            type=agent.type.name,
            model=agent.type.model,
            task=agent.task,
            state=agent.state,
            turn=agent.turn,
            input_tokens=agent.input_tokens,
            output_tokens=agent.output_tokens,
            question=agent.question,
            created_at=agent.created_at,
        )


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


class AgentWaits(events.AgentWaits, _Stored):
    pass


class AgentFinished(events.AgentFinished, _Stored):
    pass


class AgentFailed(events.AgentFailed, _Stored):
    pass


class Event(
    RootModel[
        Annotated[
            AgentStarted
            | AgentWentOn
            | ModelRequested
            | ModelResponded
            | ToolCalled
            | ToolReturned
            | AgentWaits
            | AgentFinished
            | AgentFailed,
            Field(discriminator="kind"),
        ]
    ]
):
    """An event of the contract and its position on the server."""

    @classmethod
    def of(cls, stored: reading.StoredEvent) -> Event:
        return cls.model_validate(
            {**stored.event.model_dump(), "position": stored.position}
        )
