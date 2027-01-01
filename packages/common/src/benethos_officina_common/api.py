"""What the HTTP API of the server takes and sends.

The server and its Python client use these. The web interface generates its
types from the description that the server makes of them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Final, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from benethos_officina_common.messaging.events import MAX_KEEP, Number
from benethos_officina_common.messaging.files import MAX_FILES_OF_TEXT
from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.messaging.signs import Phase
from benethos_officina_common.projects import ProjectFile
from benethos_officina_common.results import ResultOfThread
from benethos_officina_common.states import (
    AgentState,
    Author,
    HeldFor,
    NoticeReason,
    RunPurpose,
    RunState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_common.texts import (
    MAX_MESSAGE,
    BoundedText,
    GivenId,
    Name,
    PlainName,
    RemoteAddress,
)
from benethos_officina_common.users import NamedUser


def _not_blank(text: str) -> str:
    if not text.strip():
        raise ValueError("the text is empty")
    return text


# In characters.
MAX_CHAT_TITLE: Final = 80

GivenText = Annotated[BoundedText, Field(min_length=1), AfterValidator(_not_blank)]


class FromChat(BaseModel):
    """Where a thread stopped being a chat."""

    # The place of the last run that belonged to the chat.
    after_run: int
    moved_at: datetime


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
    # Missing while the thread is open, unless its result stayed out.
    result: ResultOfThread | None
    # The newest result that was taken before the thread was opened again. What came
    # after it is not taken yet.
    taken_before: ResultOfThread | None = None
    # When the coordinator found its result right, and the run of the console in which
    # it did. Both are there only where a person confirms each result. An open thread
    # waits for that person then. A further task takes both away.
    checked_at: datetime | None = None
    checked_in: UUID | None = None
    opened_at: datetime
    # Missing for a thread that was opened in its project.
    from_chat: FromChat | None = None
    # The users who opened it and who closed it. Missing when no person did. The same
    # holds for every other field of a user.
    opened_by_user: NamedUser | None
    closed_by_user: NamedUser | None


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


def _no_file_twice(ids: tuple[UUID, ...]) -> tuple[UUID, ...]:
    if len(set(ids)) < len(ids):
        raise ValueError("A file goes along once.")
    return ids


# The ids of the files that go along with a text. The server gave them when it took the
# files.
FilesOfText = Annotated[
    tuple[UUID, ...],
    Field(max_length=MAX_FILES_OF_TEXT),
    AfterValidator(_no_file_twice),
]


class NewMessage(BaseModel):
    """What a person writes to an agent while its run goes on."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[GivenText, Field(max_length=MAX_MESSAGE)]
    attachments: FilesOfText = ()


class NewCompaction(BaseModel):
    """A person asks an agent to compact its history."""

    model_config = ConfigDict(extra="forbid")

    # What the summary has to keep, in the words of the person.
    keep: Annotated[GivenText, Field(max_length=MAX_KEEP)] | None = None


class Run(BaseModel):
    id: UUID
    task: str
    state: RunState
    entered_by: Author
    # Only for a run that the server entered to bring the result of its thread in.
    purpose: RunPurpose | None
    # The thread that it belongs to and its place there, counted from 1.
    thread_id: UUID
    place: int
    # The title of the thread.
    thread: str
    # The project with its name. A chat belongs to none.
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
    # The users who entered it and who stopped it or took it out of its line.
    entered_by_user: NamedUser | None
    stopped_by_user: NamedUser | None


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
    # Whether the coordinator was woken for it. Otherwise it went along with a run that
    # began for another reason.
    wakes: bool = True
    time: datetime
    # What the thread saved since the last end that the console heard of, in the order
    # in which it did. A question has none, since its run goes on.
    files: list[ProjectFile]


class Failure(BaseModel):
    """Why the first agent of a run failed."""

    # The name of the error.
    error: str
    message: str


class FileTaken(BaseModel):
    """A file that the server took and that waits for its text."""

    id: UUID
    name: str
    kind: str
    # In bytes.
    size: int


class FileOfText(BaseModel):
    """A file that went along with a text. Its id names this version for good."""

    id: UUID
    # As it is called now.
    name: str
    version: int
    # The media type that the ending of the name stands for. Nobody looked inside.
    kind: str
    # In bytes.
    size: int
    # The name that the text knows it by, when it has another one now.
    named_before: str | None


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
    # What a person asked that summary to keep.
    keep: str | None
    # What persons wrote to its agents too late. No model has read it.
    messages_not_taken: list[str]
    # What the server told a run of the console. Other runs have none.
    notices: list[Notice]
    # The files of the project that its agents saved, in the order in which they did.
    files: list[ProjectFile]
    # The files that went along with its task, in the order of the text.
    attachments: list[FileOfText]


class TextForChat(BaseModel):
    """What a person writes into a chat, also to begin one."""

    model_config = ConfigDict(extra="forbid")

    text: GivenText
    attachments: FilesOfText = ()


class ProjectForChat(BaseModel):
    """A project that is entered together with the chat that goes into it."""

    model_config = ConfigDict(extra="forbid")

    name: PlainName
    # Asks for an empty repository. A remote in its place asks for a clone of it.
    makes_repository: bool = False
    remote: RemoteAddress | None = None


class MoveOfChat(BaseModel):
    """Names the project that a chat goes into. It is one that is there or a new one."""

    model_config = ConfigDict(extra="forbid")

    project_id: UUID | None = None
    new_project: ProjectForChat | None = None

    @model_validator(mode="after")
    def _names_one(self) -> Self:
        if (self.project_id is None) == (self.new_project is None):
            raise ValueError("Name either a project or a new one.")
        return self


class ChatChange(BaseModel):
    """Another title for a chat."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[
        Name, Field(min_length=1, max_length=MAX_CHAT_TITLE), AfterValidator(_not_blank)
    ]


class Chat(BaseModel):
    """A talk of a person with one agent, without a project."""

    id: UUID
    title: str
    opened_at: datetime
    opened_by_user: NamedUser | None
    # Each text of a person is the task of a run. The oldest comes first.
    runs: list[RunOfThread]


class NewRunOfThread(BaseModel):
    """What a person gives to enter a run in the line of a thread."""

    model_config = ConfigDict(extra="forbid")

    task: GivenText
    # The type of the first agent. Without it the server takes its own choice.
    type: GivenId | None = None
    # A line that is held goes on in the same step. Without it the run waits.
    let_line_go_on: bool = False
    attachments: FilesOfText = ()


class Answer(BaseModel):
    """What a person answers to the question of an agent."""

    model_config = ConfigDict(extra="forbid")

    answer: GivenText
    attachments: FilesOfText = ()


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
    # The place in the thread, and the thread with its title.
    place: int
    thread_id: UUID
    thread: str
    # The project with its name. A chat belongs to none.
    project_id: UUID | None
    project: str | None


class WaitingMessage(BaseModel):
    """What a person wrote to an agent that did not take it yet."""

    id: UUID
    text: str
    time: datetime
    by_user: NamedUser | None


class CompactionWish(BaseModel):
    """A person asked an agent to compact its history."""

    # What the summary has to keep, in the words of the person.
    keep: str | None
    time: datetime
    # The agent is at it. Nobody takes the wish back then.
    begun: bool
    by_user: NamedUser | None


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
    # The size at which its history is compacted next. Missing when that never happens
    # or nobody said it yet.
    compacts_at: int | None
    # What a person asked for and the agent did not do yet.
    compaction_wish: CompactionWish | None
    # Why it is paused, and since when it has had no answer for this reason. Both stay
    # while the agent tries again, until the model answers.
    pause_reason: PauseReason | None
    paused_since: datetime | None
    # When it goes on by itself. It is there only for one that is paused while its
    # provider is away. With every other reason it waits for a person.
    goes_on_at: datetime | None
    # The user who last ended a pause of it. The server did it when this is missing.
    went_on_by_user: NamedUser | None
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

    what: Literal["run", "thread", "project", "waiting", "memory"]
    # A run names its thread and its project, and a thread its project. The memory names
    # its project. The list of what waits for a person names nothing.
    run_id: UUID | None
    thread_id: UUID | None
    project_id: UUID | None
