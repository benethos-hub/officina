"""What the HTTP API of the server takes and sends.

The server and its Python client use these. The web interface generates its
types from the description that the server makes of them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from agent_xt_common.messaging.console import MAX_NOTE, Mode, Papers
from agent_xt_common.messaging.events import Number
from agent_xt_common.messaging.links import ProjectLink, ProjectLinks
from agent_xt_common.messaging.signs import Phase
from agent_xt_common.messaging.turns import Instructions
from agent_xt_common.states import (
    AgentState,
    Author,
    FilePlace,
    HeldFor,
    NoticeReason,
    ResultState,
    RunState,
    ThreadKind,
    ThreadState,
)
from agent_xt_common.texts import (
    MAX_MESSAGE,
    BoundedText,
    BranchName,
    CredentialSecret,
    CredentialUser,
    FolderNames,
    GivenId,
    Name,
    PlainName,
    RemoteAddress,
    RepositoryName,
)


def _not_blank(text: str) -> str:
    if not text.strip():
        raise ValueError("the text is empty")
    return text


# Each one needs a worker.
ThreadsAtWork = Annotated[int, Field(ge=1, le=20)]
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
    # Whether the system makes that repository and chose its name.
    makes_repository: bool
    # The branch that its threads start from. Without one that is what is checked
    # out.
    start_branch: str | None
    # The address of the repository at a Git server.
    remote: str | None
    # Whether the server holds a credential for it. The API never shows one.
    has_credential: bool
    # Whether each of its threads gets a branch with a lasting name.
    lasting_branches: bool
    # Whether a confirmed result moves the branch that its threads start from. In a
    # repository that a person named it moves only while it is checked out nowhere.
    moves_start: bool
    # The type of the agent in its console. Without one the server takes its own
    # choice.
    coordinator: str | None
    # The logical name of the model of that agent, in place of the one of its type.
    coordinator_model: str | None
    # Whether the console hears of a thread that came to rest or asks something.
    notices: bool
    # How many of its threads work side by side at most.
    threads_at_work: int
    # What the coordinator reads in the repository: files, or folders with all that
    # is in them.
    papers: list[str]
    # Who confirms the result of a thread, and who answers its question.
    results: Mode
    questions: Mode
    # Where its files lie.
    files_at: FilePlace
    # The folders at the workers that its agents read.
    folders: list[str]
    # The pages that its agents read by name.
    links: list[ProjectLink]
    created_at: datetime
    # An archived project can be read and takes no task. Its name is free for another.
    archived_at: datetime | None


class NewProject(BaseModel):
    """What a person gives to enter a project."""

    model_config = ConfigDict(extra="forbid")

    name: PlainName
    description: BoundedText = ""
    instructions: Instructions = ""
    repository: RepositoryName | None = None
    # Asks for a repository that the system makes. Nothing else names one then.
    makes_repository: bool = False
    start_branch: BranchName | None = None
    remote: RemoteAddress | None = None
    lasting_branches: bool = False
    moves_start: bool = False
    coordinator: GivenId | None = None
    coordinator_model: GivenId | None = None
    notices: bool = True
    threads_at_work: ThreadsAtWork = 3
    papers: Papers = ()
    results: Mode = Mode.AUTO
    questions: Mode = Mode.AUTO
    files_at: FilePlace = FilePlace.SERVER
    folders: FolderNames = ()
    links: ProjectLinks = ()

    @model_validator(mode="after")
    def _names_no_other_repository(self) -> Self:
        named = (self.repository, self.start_branch, self.remote)
        if self.makes_repository and any(one is not None for one in named):
            raise ValueError(
                "a repository that the system makes takes no name, no branch to start"
                " from and no remote"
            )
        return self


class ProjectChange(BaseModel):
    """What a person changes in a project. A field that is left out stays."""

    model_config = ConfigDict(extra="forbid")

    description: BoundedText = ""
    instructions: Instructions = ""
    start_branch: BranchName | None = None
    remote: RemoteAddress | None = None
    lasting_branches: bool = False
    moves_start: bool = False
    coordinator: GivenId | None = None
    coordinator_model: GivenId | None = None
    notices: bool = True
    threads_at_work: ThreadsAtWork = 3
    papers: Papers = ()
    results: Mode = Mode.AUTO
    questions: Mode = Mode.AUTO
    files_at: FilePlace = FilePlace.SERVER
    folders: FolderNames = ()
    links: ProjectLinks = ()


class ProjectReturn(BaseModel):
    """What a person gives to take a project out of the archive."""

    model_config = ConfigDict(extra="forbid")

    # Needed when another project has its name by now.
    name: PlainName | None = None


class ProjectFile(BaseModel):
    """One version of a file of a project."""

    name: str
    # The first version of a name is 1.
    version: int
    # In bytes.
    size: int
    # The media type that the ending of the name stands for. Nobody looked inside.
    kind: str
    saved_at: datetime
    # The run whose agent saved it, with its thread and the title of that. Without
    # them a person did.
    run_id: UUID | None
    thread_id: UUID | None
    thread: str | None


class NewCredential(BaseModel):
    """What a person gives so that workers can sign in at the remote of a project."""

    model_config = ConfigDict(extra="forbid")

    # Many Git servers take any name beside a token.
    user: CredentialUser = "agent-xt"
    secret: CredentialSecret


class ResultOfThread(BaseModel):
    """What became of the result of a closed thread."""

    state: ResultState
    # The commit that was brought in or was to be.
    commit: str | None
    # The branch that threads start from, once a worker looked it up.
    start_branch: str | None


class Thread(BaseModel):
    """Runs towards one aim, one after another."""

    id: UUID
    project_id: UUID
    title: str
    # It is part of the name of its branch.
    short: str
    kind: ThreadKind
    opened_by: Author
    state: ThreadState
    # The run behind which the others wait until somebody lets the line go on, and
    # why. Nothing holds the line when they are missing.
    held_by: UUID | None
    held_for: HeldFor | None
    # Its branch with a lasting name, once a run has left work there.
    branch: str | None
    # Missing while the thread is open, or when it was closed before this was kept.
    result: ResultOfThread | None
    opened_at: datetime


class ThreadEnd(BaseModel):
    """What a person gives to close a thread."""

    model_config = ConfigDict(extra="forbid")

    # Whether its result is confirmed and is brought in, when the project does that.
    take_result: bool = False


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
    entered_by: Author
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
    # The branch of the remote and its commit when the run began. Missing for a project
    # without a remote.
    remote_branch: str | None
    remote_commit: str | None
    # The first branch with work that an agent of it finished there.
    branch: str | None
    commit: str | None
    opened_at: datetime


class Notice(BaseModel):
    """What the server tells the console about a thread of the project."""

    # The thread with its title, and who opened it.
    thread_id: UUID
    thread: str
    opened_by: Author
    # The run that came to its end or whose agent asks.
    run_id: UUID
    reason: NoticeReason
    # The answer of the run or the question. It is empty for a run that was stopped.
    text: str
    time: datetime


class Note(BaseModel):
    """A text that the coordinator of a project keeps for its later runs."""

    name: str
    text: str
    written_by: Author
    written_at: datetime


class NoteText(BaseModel):
    """What a person writes into a note."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[GivenText, Field(max_length=MAX_NOTE)]


class Failure(BaseModel):
    """Why the first agent of a run failed."""

    # The name of the error.
    error: str
    message: str


class RunOfThread(Run):
    """A run with what a person reads of it in its thread."""

    # The result of its first agent. One that failed or was stopped has none.
    answer: str | None
    # Only a run that failed has one.
    failure: Failure | None
    # What a run of the console left of itself for the later ones.
    summary: str | None
    # A run of the console that folds the summaries up to this run into the one of the
    # conversation, and what it wrote. Other runs have neither.
    folds_to: int | None
    conversation: str | None
    # What persons wrote to its agents too late. No model has read it.
    messages_not_taken: list[str]
    # What the server told a run of the console. Other runs have none.
    notices: list[Notice]
    # The files of the project that its agents saved, in the order in which they did.
    files: list[ProjectFile]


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
    # The tokens of its newest request that was answered, and how many the context of
    # its model holds. The second one can be unknown.
    context_tokens: int | None
    context_window: int | None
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


class RequestAtWork(BaseModel):
    """How far the answer of a model to an agent is.

    Only the live connection sends this. The next one takes its place, and after
    ``SIGN_LASTS`` seconds without another one it counts no more.
    """

    kind: Literal["request_at_work"] = "request_at_work"
    run_id: UUID
    agent_id: UUID
    # Missing once the request is over.
    phase: Phase | None
    # Since the request was sent.
    seconds: int
    # What the answer has so far, as an estimate.
    tokens: int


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
