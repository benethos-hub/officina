"""The events as the HTTP API sends them: each with its position on the server."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, RootModel

from benethos_officina_common.messaging import events
from benethos_officina_common.users import NamedUser

# A field with a default is always there in what the server sends.
_SENT = ConfigDict(json_schema_serialization_defaults_required=True)


class _Stored(BaseModel):
    model_config = _SENT

    position: int


class _ByUser(_Stored):
    # The user who wrote the message, answered the question or decided on the command.
    # The server adds it. No agent and no worker knows it.
    by_user: NamedUser | None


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


class ToolReturned(events.ToolReturned, _ByUser):
    pass


class CommandChecked(events.CommandChecked, _ByUser):
    pass


class WebSearched(events.WebSearched, _Stored):
    pass


class SkillLoadEnded(events.SkillLoadEnded, _Stored):
    pass


class BranchStored(events.BranchStored, _Stored):
    pass


class BranchLeft(events.BranchLeft, _Stored):
    pass


class BranchPushed(events.BranchPushed, _Stored):
    pass


class CopyKept(events.CopyKept, _Stored):
    pass


class MessageTaken(events.MessageTaken, _ByUser):
    pass


class MessageNotTaken(events.MessageNotTaken, _ByUser):
    pass


class AgentCompacted(events.AgentCompacted, _Stored):
    pass


class CompactionFailed(events.CompactionFailed, _Stored):
    pass


class CompactionNotDone(events.CompactionNotDone, _Stored):
    pass


class AgentReminded(events.AgentReminded, _Stored):
    pass


class AgentWaits(events.AgentWaits, _Stored):
    pass


class AgentPaused(events.AgentPaused, _Stored):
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
    | WebSearched
    | SkillLoadEnded
    | BranchStored
    | BranchLeft
    | BranchPushed
    | CopyKept
    | MessageTaken
    | MessageNotTaken
    | AgentCompacted
    | CompactionFailed
    | CompactionNotDone
    | AgentReminded
    | AgentWaits
    | AgentPaused
    | AgentFinished
    | AgentFailed
)


class Event(RootModel[Annotated[StoredEvent, Field(discriminator="kind")]]):
    """An event of the contract and its position on the server."""
