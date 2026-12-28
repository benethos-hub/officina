"""What the API sends. The web interface generates its types from these."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, RootModel

from agent_xt_common import events
from agent_xt_server.domain import reading

# A field with a default is always there in what the server sends.
_SENT = ConfigDict(json_schema_serialization_defaults_required=True)


class Run(BaseModel):
    id: UUID
    task: str
    state: reading.RunState
    opened_at: datetime

    @classmethod
    def of(cls, run: reading.Run) -> Run:
        return cls(id=run.id, task=run.task, state=run.state, opened_at=run.opened_at)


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
