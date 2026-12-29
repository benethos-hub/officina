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
from agent_xt_common.messaging.turns import MAX_MESSAGE, Instructions
from agent_xt_common.states import AgentState, RunState, ThreadState
from agent_xt_common.texts import (
    BoundedText,
    BranchName,
    GivenId,
    Name,
    PlainName,
    RepositoryName,
)

# A field with a default is always there in what the server sends.
_SENT = ConfigDict(json_schema_serialization_defaults_required=True)


def _not_blank(text: str) -> str:
    if not text.strip():
        raise ValueError("the text is empty")
    return text


GivenText = Annotated[BoundedText, Field(min_length=1), AfterValidator(_not_blank)]


class Project(BaseModel):
    """Threads that belong together, and what holds for all of them."""

    id: UUID
    name: str
    description: str
    # Every agent of the project gets them, behind the instructions of its type.
    instructions: str
    # The name of the repository that its agents work on.
    repository: str | None
    # The branch that its threads start from. Without one that is what is checked
    # out.
    start_branch: str | None
    # Whether each of its threads gets a branch with a lasting name.
    lasting_branches: bool
    created_at: datetime


class NewProject(BaseModel):
    """What a person gives to enter a project."""

    model_config = ConfigDict(extra="forbid")

    name: PlainName
    description: BoundedText = ""
    instructions: Instructions = ""
    repository: RepositoryName | None = None
    start_branch: BranchName | None = None
    lasting_branches: bool = False


class ProjectChange(BaseModel):
    """What a person changes in a project. A field that is left out stays."""

    model_config = ConfigDict(extra="forbid")

    description: BoundedText = ""
    instructions: Instructions = ""
    start_branch: BranchName | None = None
    lasting_branches: bool = False


class Thread(BaseModel):
    """Runs towards one aim, one after another."""

    id: UUID
    project_id: UUID
    title: str
    # It is part of the name of its branch.
    short: str
    state: ThreadState
    # The run that failed or was stopped. Those behind it wait until a person lets
    # the line go on. Nothing holds the line when it is missing.
    held_by: UUID | None
    # Its branch with a lasting name, once a run has left work there.
    branch: str | None
    opened_at: datetime


class NewThread(BaseModel):
    """What a person gives to open a thread in a project."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[Name, Field(min_length=1), AfterValidator(_not_blank)]
    # Without one the server makes it from the title.
    short: PlainName | None = None


class NewMessage(BaseModel):
    """What a person writes to an agent while its run goes on."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[GivenText, Field(max_length=MAX_MESSAGE)]


class Run(BaseModel):
    id: UUID
    task: str
    state: RunState
    # The thread that it belongs to and its place there, counted from 1.
    thread_id: UUID | None
    place: int | None
    # The title of the thread, and its project with the name.
    thread: str | None
    project_id: UUID | None
    project: str | None
    # The branch and the commit at which it started in the repository of its project.
    start_branch: str | None
    start_commit: str | None
    # The first branch with work that an agent of it finished there.
    branch: str | None
    commit: str | None
    opened_at: datetime


class RunOfThread(Run):
    """A run with what a person reads of it in its thread."""

    # The result of its first agent. One that failed or was stopped has none.
    answer: str | None
    # What persons wrote to its agents too late. No model has read it.
    messages_not_taken: list[str]


class NewRun(BaseModel):
    """What a person gives to start a run."""

    model_config = ConfigDict(extra="forbid")

    task: GivenText
    # The type of the first agent. Without it the server takes its own choice.
    type: GivenId | None = None


class NewRunOfThread(NewRun):
    """What a person gives to enter a run in the line of a thread."""

    # A line that is held goes on in the same step. Without it the run waits.
    let_line_go_on: bool = False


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


class WaitingForPerson(BaseModel):
    """A question or a command on which a person has to decide.

    One of the two is there.
    """

    agent_id: UUID
    # The name of its type.
    agent: str
    question: str | None
    command: WaitingCommand | None
    # When the agent began to wait.
    since: datetime
    run_id: UUID
    # The task of the run.
    task: str
    # The place in the thread, the thread and the project. They are missing for a
    # run without a thread.
    place: int | None
    thread_id: UUID | None
    thread: str | None
    project_id: UUID | None
    project: str | None


class WaitingMessage(BaseModel):
    """What a person wrote to an agent that did not take it yet."""

    id: UUID
    text: str
    time: datetime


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
    # They are on their way to it, in their order.
    messages: list[WaitingMessage]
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


class Change(BaseModel):
    """Something is new or changed that a list shows.

    Only the live connection sends this. It names what changed. The rest is read
    with a request.
    """

    what: Literal["run", "thread", "project", "waiting"]
    # A run names its thread and its project, and a thread its project. The list of
    # what waits for a person names nothing.
    run_id: UUID | None
    thread_id: UUID | None
    project_id: UUID | None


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


class WebSearched(events.WebSearched, _Stored):
    pass


class BranchStored(events.BranchStored, _Stored):
    pass


class CopyKept(events.CopyKept, _Stored):
    pass


class MessageTaken(events.MessageTaken, _Stored):
    pass


class MessageNotTaken(events.MessageNotTaken, _Stored):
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
    | WebSearched
    | BranchStored
    | CopyKept
    | MessageTaken
    | MessageNotTaken
    | AgentWaits
    | AgentFinished
    | AgentFailed
)


class Event(RootModel[Annotated[StoredEvent, Field(discriminator="kind")]]):
    """An event of the contract and its position on the server."""
