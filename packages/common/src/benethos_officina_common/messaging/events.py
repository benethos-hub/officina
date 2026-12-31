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

from benethos_officina_common.descriptions.skills import Packages, Programs, SkillName
from benethos_officina_common.messages import ContractError
from benethos_officina_common.messaging.outcomes import Outcome
from benethos_officina_common.texts import (
    MAX_NAMES,
    MAX_NUMBER,
    AnyBranch,
    BoundedText,
    BranchName,
    Commit,
    GivenId,
    Name,
    Names,
    PageAddress,
    Text,
)

CONTRACT: Final = 6
# The header that carries the id of an event. JetStream reads it to store a
# message once. The message of an event has no other header.
ID_HEADER = "Nats-Msg-Id"
# The most pages and the most questions of one search.
MAX_PAGES: Final = 20
MAX_QUERIES: Final = 5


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
    # What it was told about the earlier runs of its thread.
    record: Text | None
    # What came with the task from the memory. Missing when nothing did, and in events
    # from before it was sent.
    from_memory: Text | None = None
    # What it was told of the files, links and folders that persons gave its project.
    # Missing when it was told of none, and in events from before it was sent.
    attachments: Text | None = None


# Why a later turn began. A worker that was stopped gave its turn back, and one
# that was lost did not.
WentOn = Literal["worker_lost", "worker_stopped", "results", "provider_away"]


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


# What a person asks a summary to keep, in characters.
MAX_KEEP: Final = 1_000
# The most calls that an event of a compaction names in one field. The others are left
# out, since an id can be long.
MAX_CALLS_NAMED: Final = 20
Keep = Annotated[BoundedText, Field(min_length=1, max_length=MAX_KEEP)]
_CallIds = Annotated[tuple[GivenId, ...], Field(max_length=MAX_CALLS_NAMED)]
# What a request of a compaction is for. In the first ones the agent keeps in the memory
# what matters. Then it writes the summary, and a shorter one when that was too long.
CompactionPurpose = Literal["points", "summary", "shorter_summary"]
# Why a history is compacted. The model refused it as too large in the last case.
CompactionCause = Literal["limit", "person", "too_large"]


class ModelRequestedData(_Part):
    request: Number
    # Missing when the request does not belong to a compaction, and in events from
    # before there were any.
    purpose: CompactionPurpose | None = None


class ModelRespondedData(_Part):
    text: Text
    tools: Names
    tools_cut: bool
    input_tokens: Count
    output_tokens: Count
    # Parts of the two numbers above. They are 0 when the provider says nothing about
    # them, and events from before the fifth contract have none.
    cache_read_tokens: Count | None
    cache_write_tokens: Count | None
    thinking_tokens: Count | None
    # What the context of the model holds at most. The input tokens above fill it.
    # Missing when the worker does not know it, and in events from before it was sent.
    context_window: Count | None = None
    # The size of the context at which the history of this agent is compacted next.
    # Missing when that never happens, and in events from before it was sent.
    compacts_at: Count | None = None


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


class FoundPage(_Part):
    """A page that a search of the web returned."""

    title: Name
    address: PageAddress


class WebSearchedData(_Part):
    """What left the system for a search of the web, and the pages it returned."""

    call_id: GivenId
    # What the agent asked.
    question: Text
    # What the model that searches asked the web, in its own words.
    queries: Annotated[tuple[Name, ...], Field(max_length=MAX_QUERIES)]
    # Empty when the search failed.
    pages: Annotated[tuple[FoundPage, ...], Field(max_length=MAX_PAGES)]
    # What the model that searches used.
    input_tokens: Count
    output_tokens: Count


class ThreadBranchData(_Part):
    """What became of the branch of a thread when an agent left its work."""

    branch: BranchName
    # It points to the work now, or it stays where it was. Then it holds something
    # that the work does not, or it is checked out in the repository.
    outcome: Literal["moved", "beside", "in_use"]


class BranchStoredData(_Part):
    """Where the work of an agent in its working copy went."""

    branch: BranchName
    commit: Commit
    # The owner of the working copy that took the branch. Without one it went
    # into the repository of the run.
    origin: UUID | None
    # Missing when the thread has no branch with a lasting name.
    thread: ThreadBranchData | None


class BranchLeftData(_Part):
    """Where work of an agent below went that is not in the work of this one."""

    branch: BranchName
    commit: Commit
    # As for the work of the agent itself.
    origin: UUID | None


class BranchPushedData(_Part):
    """A branch that a command of an agent pushed to the remote of the project."""

    call_id: GivenId
    branch: AnyBranch
    commit: Commit


class CopyKeptData(_Part):
    """Where the workplace of an agent stays that could not be closed."""

    # Its name below the folder for workplaces. Where that is stands in the
    # log of the worker.
    folder: Name


class PersonMessageData(_Part):
    """What a person wrote to an agent while its run went on."""

    id: UUID
    text: Text


class AgentFinishedData(_Part):
    result: Text
    requests: Count
    input_tokens: Count
    output_tokens: Count
    # Only the runs have one that the server enters to bring a result in.
    outcome: Outcome | None = None


class MissingNeeds(_Part):
    """What a skill needs and the image of the sandbox does not hold."""

    programs: Programs
    python_packages: Packages


class SkillLoadEndedData(_Part):
    """How it went when an agent loaded a skill."""

    call_id: GivenId
    skill: SkillName
    # Whether the agent got the instructions.
    loaded: bool
    # Missing when nobody looked, as for an agent that runs no commands.
    missing: MissingNeeds | None


class AgentCompactedData(_Part):
    """What stands in the place of the history of an agent from now on."""

    # The size of the context before it. The next answer says the new one.
    context_tokens: Count
    asked_by: CompactionCause
    # What a person asked to keep, now or at an earlier compaction.
    keep: Keep | None
    summary: Text
    # What stays word for word beside the instructions and the task: the messages of
    # persons, and the calls that asked the level above, each with its answer.
    messages: Annotated[tuple[UUID, ...], Field(max_length=MAX_NAMES)]
    answers: _CallIds
    # The points that the agent is told of, and the skills that it had loaded.
    points: Annotated[tuple[Number, ...], Field(max_length=MAX_NAMES)]
    skills: Annotated[tuple[SkillName, ...], Field(max_length=MAX_NAMES)]
    # The calls whose results were too large for the one that wrote the summary.
    left_out: _CallIds
    # What the compaction used. The tokens from the cache are a part of the input.
    requests: Count
    input_tokens: Count
    cache_read_tokens: Count
    output_tokens: Count


class CompactionFailedData(_Part):
    """Why a history stays as it is."""

    reason: Text
    asked_by: CompactionCause
    # The size of the context at which it is tried again.
    next_at: Count | None


class CompactionNotDoneData(_Part):
    # What the person asked to keep.
    keep: Keep | None


class AgentRemindedData(_Part):
    # What the agent was told, with the names of the files.
    text: Text


class AgentFailedData(_Part):
    error: Name
    message: Text


class EventFrame(_Part):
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
    data: AgentFailedData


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
