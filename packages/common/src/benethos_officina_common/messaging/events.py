"""The events an agent reports, and their form as a message.

Every event has the same frame. The field ``kind`` says which event it is
and what its ``data`` holds. The module ``event_data`` describes that.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError

from benethos_officina_common.messages import ContractError
from benethos_officina_common.messaging.event_data import (
    AgentCompactedData,
    AgentFailedData,
    AgentFinishedData,
    AgentRemindedData,
    AgentStartedData,
    AgentWaitsData,
    AgentWentOnData,
    BranchLeftData,
    BranchPushedData,
    BranchStoredData,
    CommandCheckedData,
    CompactionFailedData,
    CompactionNotDoneData,
    CopyKeptData,
    EventPart,
    ModelRequestedData,
    ModelRespondedData,
    Number,
    PersonMessageData,
    SkillLoadEndedData,
    ToolCalledData,
    ToolReturnedData,
    UtcTime,
    WebSearchedData,
)
from benethos_officina_common.messaging.pauses import AgentPausedData

CONTRACT: Final = 6


# The header that carries the id of an event. JetStream reads it to store a
# message once. The message of an event has no other header.
ID_HEADER = "Nats-Msg-Id"


class EventFrame(EventPart):
    """The fields that every event has."""

    contract: Literal[6] = CONTRACT
    id: UUID
    run_id: UUID
    agent_id: UUID
    # The turn of the agent in which it happened.
    turn: Number
    seq: Number
    time: UtcTime


class AgentStarted(EventFrame):
    kind: Literal["agent_started"] = "agent_started"
    data: AgentStartedData


class AgentWentOn(EventFrame):
    kind: Literal["agent_went_on"] = "agent_went_on"
    data: AgentWentOnData


class ModelRequested(EventFrame):
    kind: Literal["model_requested"] = "model_requested"
    data: ModelRequestedData


class ModelResponded(EventFrame):
    kind: Literal["model_responded"] = "model_responded"
    data: ModelRespondedData


class ToolCalled(EventFrame):
    kind: Literal["tool_called"] = "tool_called"
    data: ToolCalledData


class ToolReturned(EventFrame):
    kind: Literal["tool_returned"] = "tool_returned"
    data: ToolReturnedData


class CommandChecked(EventFrame):
    kind: Literal["command_checked"] = "command_checked"
    data: CommandCheckedData


class WebSearched(EventFrame):
    kind: Literal["web_searched"] = "web_searched"
    data: WebSearchedData


class SkillLoadEnded(EventFrame):
    kind: Literal["skill_load_ended"] = "skill_load_ended"
    data: SkillLoadEndedData


class BranchStored(EventFrame):
    kind: Literal["branch_stored"] = "branch_stored"
    data: BranchStoredData


class BranchLeft(EventFrame):
    """The agent is at its end and did not merge this branch from below."""

    kind: Literal["branch_left"] = "branch_left"
    data: BranchLeftData


class BranchPushed(EventFrame):
    kind: Literal["branch_pushed"] = "branch_pushed"
    data: BranchPushedData


class CopyKept(EventFrame):
    kind: Literal["copy_kept"] = "copy_kept"
    data: CopyKeptData


class MessageTaken(EventFrame):
    """The next request of the agent to its model holds the message."""

    kind: Literal["message_taken"] = "message_taken"
    data: PersonMessageData


class MessageNotTaken(EventFrame):
    """The agent came to its end before it took the message."""

    kind: Literal["message_not_taken"] = "message_not_taken"
    data: PersonMessageData


class AgentCompacted(EventFrame):
    kind: Literal["agent_compacted"] = "agent_compacted"
    data: AgentCompactedData


class CompactionFailed(EventFrame):
    kind: Literal["compaction_failed"] = "compaction_failed"
    data: CompactionFailedData


class CompactionNotDone(EventFrame):
    """The agent came to its end before it did what a person asked for."""

    kind: Literal["compaction_not_done"] = "compaction_not_done"
    data: CompactionNotDoneData


class AgentReminded(EventFrame):
    """The next request to the model tells the agent of what would be lost."""

    kind: Literal["agent_reminded"] = "agent_reminded"
    data: AgentRemindedData


class AgentWaits(EventFrame):
    kind: Literal["agent_waits"] = "agent_waits"
    data: AgentWaitsData


class AgentPaused(EventFrame):
    kind: Literal["agent_paused"] = "agent_paused"
    data: AgentPausedData


class AgentFinished(EventFrame):
    kind: Literal["agent_finished"] = "agent_finished"
    data: AgentFinishedData


class AgentFailed(EventFrame):
    kind: Literal["agent_failed"] = "agent_failed"
    data: AgentFailedData


Event = Annotated[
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
    | AgentFailed,
    Field(discriminator="kind"),
]


_EVENT: TypeAdapter[Event] = TypeAdapter(Event)


def event_to_bytes(event: Event) -> bytes:
    """Return the event as the bytes of a message."""
    return _EVENT.dump_json(event)


def event_from_bytes(message: bytes) -> Event:
    """Return the event a message holds, or raise ``ContractError``."""
    try:
        return _EVENT.validate_json(message)
    except ValidationError:
        raise ContractError("the message is no event of the contract") from None
