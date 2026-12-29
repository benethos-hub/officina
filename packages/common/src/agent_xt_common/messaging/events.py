"""The events an agent reports, and their form as a message.

Every event has the same frame. The field ``kind`` says which event it is
and what its ``data`` holds.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)

from agent_xt_common.messages import ContractError
from agent_xt_common.texts import MAX_NAMES, GivenId, Name, Names, Text

CONTRACT: Final = 3
# The header that carries the id of an event. JetStream reads it to store a
# message once. The message of an event has no other header.
ID_HEADER = "Nats-Msg-Id"
# The largest whole number that a browser holds exactly.
MAX_NUMBER = 2**53 - 1


def _in_utc(time: datetime) -> datetime:
    try:
        return time.astimezone(UTC)
    except OverflowError:
        raise ValueError("the time has no form in UTC") from None


UtcTime = Annotated[AwareDatetime, AfterValidator(_in_utc)]
Count = Annotated[int, Field(ge=0, le=MAX_NUMBER)]
Number = Annotated[int, Field(ge=1, le=MAX_NUMBER)]


class _Part(BaseModel):
    """What the frame and the data of every event have in common."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class AgentStartedData(_Part):
    agent: Name
    model: Name
    task: Text


# Why a later turn began. A worker that was stopped gave its turn back, and one
# that was lost did not.
WentOn = Literal["worker_lost", "worker_stopped", "results"]


class AgentWentOnData(_Part):
    """Why a later turn began."""

    reason: WentOn


class WaitingCall(_Part):
    """A call of a tool whose result comes from outside the turn."""

    call_id: GivenId
    tool: Name
    # The result of another agent or of a message, or the verdict of a person
    # on a command.
    waits_for: Literal["result", "verdict"]


class AgentWaitsData(_Part):
    calls: Annotated[tuple[WaitingCall, ...], Field(min_length=1, max_length=MAX_NAMES)]


class ModelRequestedData(_Part):
    request: Number


class ModelRespondedData(_Part):
    text: Text
    tools: Names
    tools_cut: bool
    input_tokens: Count
    output_tokens: Count


class ToolCalledData(_Part):
    call_id: GivenId
    tool: Name
    arguments: Text


class ToolReturnedData(_Part):
    call_id: GivenId
    tool: Name
    succeeded: bool
    result: Text


class CommandCheckedData(_Part):
    """What a stage of the check said about a command."""

    call_id: GivenId
    stage: Literal["rules", "judge", "person"]
    verdict: Literal["allow", "refuse", "unsure"]
    reason: Text
    # What the judge used. The other stages ask no model.
    input_tokens: Count
    output_tokens: Count


class BranchStoredData(_Part):
    """Where the work of an agent in its working copy went."""

    branch: Name
    commit: Annotated[str, Field(pattern="^([0-9a-f]{40}|[0-9a-f]{64})$")]
    # The owner of the working copy that took the branch. Without one it went
    # into the repository that the worker was started on.
    origin: UUID | None


class CopyKeptData(_Part):
    """Where the working copy of an agent stays that could not be closed."""

    # Its name below the folder for working copies. Where that is stands in the
    # log of the worker.
    folder: Name


class AgentFinishedData(_Part):
    result: Text
    requests: Count
    input_tokens: Count
    output_tokens: Count


class AgentFailedData(_Part):
    error: Name
    message: Text


class EventFrame(_Part):
    """The fields that every event has."""

    contract: Literal[3] = CONTRACT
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


class BranchStored(EventFrame):
    kind: Literal["branch_stored"] = "branch_stored"
    data: BranchStoredData


class CopyKept(EventFrame):
    kind: Literal["copy_kept"] = "copy_kept"
    data: CopyKeptData


class AgentWaits(EventFrame):
    kind: Literal["agent_waits"] = "agent_waits"
    data: AgentWaitsData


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
    | BranchStored
    | CopyKept
    | AgentWaits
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
