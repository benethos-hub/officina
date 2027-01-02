"""What the HTTP API answers for a list with filters."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.projects import Project, ProjectFile, ProjectStep
from benethos_officina_common.states import (
    Author,
    HeldFor,
    ProjectFilter,
    ResultReason,
    ResultState,
    RunState,
    ThreadKind,
    ThreadStanding,
    ThreadState,
)
from benethos_officina_common.threads import Thread
from benethos_officina_common.users import NamedUser


class HeldLine(BaseModel):
    """The line of a thread that is held while runs wait in it.

    It goes on when somebody lets it.
    """

    thread_id: UUID
    thread: str
    # It can be the console of its project.
    kind: ThreadKind
    project_id: UUID
    project: str
    # The run behind which the others wait, its place, its state and why it holds them.
    held_by: UUID
    place: int
    state: RunState
    held_for: HeldFor
    # How many runs wait in the line, and since when the first of them is held up.
    in_line: int
    since: datetime


class WaitingResult(BaseModel):
    """The result of a thread on which a person decides. No run waits for that.

    The coordinator checked it, and the person confirms it. Or somebody took it, and it
    did not arrive where its project wants it.
    """

    thread_id: UUID
    thread: str
    project_id: UUID
    project: str
    # What became of it, or that a person has to confirm it.
    result_state: ResultState | Literal["to_confirm"]
    # Why it did not arrive, and what the agent said about it.
    reason: ResultReason | None
    said: str | None
    # The run of the console in which the coordinator found it right, if it did.
    checked_in: UUID | None
    # Whether work goes somewhere when a person takes it or asks for it again. A thread
    # can have left none, and a project can want it nowhere.
    moves_work: bool
    # The Git server that it goes to then. Without one it goes into the branch that
    # threads start from.
    git_server: GitServer | None
    # When it was checked, or when somebody took it or asked for it the last time.
    since: datetime


class PausedForPerson(BaseModel):
    """An agent that is paused until somebody puts the reason in order.

    An agent whose provider is away is none of them. It goes on by itself.
    """

    agent_id: UUID
    # The name of its type.
    agent: str
    pause_reason: PauseReason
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


class EveryPause(BaseModel):
    """Which pauses end: those of every agent that is paused for this reason."""

    reason: PauseReason


class ProjectInList(Project):
    """A project with what a list of projects says about it."""

    # The first filter that it fits. What needs a person comes first.
    standing: ProjectFilter
    # How many questions, commands and pauses wait for the one who asks, how many lines
    # are held while runs wait in them, on how many results that user decides, and in
    # how many threads any of it is.
    questions_waiting: int
    commands_waiting: int
    pauses_waiting: int
    lines_waiting: int
    results_waiting: int
    threads_waiting: int
    # On how many points for its memory that user decides. They belong to no run.
    points_waiting: int
    # Whether the archives of its memory have reached their limit. That stops nothing.
    archive_full: bool
    # How many runs are at work, and in how many threads. The console is one too.
    runs_working: int
    threads_working: int
    # How many threads left work that new threads do not start with.
    threads_outside: int
    # When a run was entered last. Missing when it has none.
    last_run_at: datetime | None


class ProjectsByState(BaseModel):
    """How many projects each filter would show."""

    # Those that are not in the archive.
    every: int
    needs_person: int
    working: int
    at_rest: int
    archived: int


class ProjectList(BaseModel):
    """The projects that fit, in the order of their names."""

    projects: list[ProjectInList]
    # They count under the text that was given, and not under the state.
    by_state: ProjectsByState


class LastRun(BaseModel):
    """The run at the end of the line of a thread."""

    id: UUID
    place: int
    state: RunState
    opened_at: datetime


class ThreadInPage(Thread):
    """A thread with what a list of threads says about it."""

    standing: ThreadStanding
    # How many runs it has, and how many of them wait in its line.
    runs: int
    in_line: int
    # Whether one of them is at work.
    working: bool
    last_run: LastRun | None
    # How many questions, commands and pauses wait there, whoever decides on them.
    questions_waiting: int
    commands_waiting: int
    pauses_waiting: int
    # Its branch with a lasting name, or the last one that a run of it left.
    work_branch: str | None


class ThreadsByState(BaseModel):
    """How many threads each filter for the state would show."""

    every: int
    open: int
    closed: int
    working: int
    waiting: int
    outside: int


class ThreadsByOpener(BaseModel):
    """How many threads each filter for who opened them would show."""

    every: int
    person: int
    coordinator: int


class ThreadPage(BaseModel):
    """Some of the threads of a project, the one that was opened last first."""

    threads: list[ThreadInPage]
    # Whether older ones follow. The id of the last one here asks for them.
    older: bool
    # Each group counts under the other filters that were given, and not its own.
    by_state: ThreadsByState
    by_opener: ThreadsByOpener


# The server opens no thread for work.
Opener = Literal[Author.PERSON, Author.COORDINATOR]
ThreadsInPage = Annotated[int, Field(ge=1, le=100)]


class FilesByGroup(BaseModel):
    """How many files each filter for the group would show."""

    picture: int
    document: int
    table: int
    text: int
    other: int


class FilePage(BaseModel):
    """Some of the attachments or of the results of a project."""

    # Each one in its newest version.
    files: list[ProjectFile]
    # Whether others follow.
    more: bool
    # How many there are in all, whatever was asked for.
    total: int
    # They count under the text that was given, and not under the group.
    by_group: FilesByGroup


class RemovedFile(BaseModel):
    """A file that was removed with all its versions and can be brought back."""

    # That of the removal. A file that is removed again gets another one.
    id: UUID
    name: str
    # The media type that the ending of the name stands for. Nobody looked inside.
    kind: str
    belongs_to: FileSide
    # In bytes, of its newest version.
    size: int
    versions: int
    removed_at: datetime
    # Whether a person or the coordinator removed it, and the user. The user is missing
    # when the coordinator did.
    removed_by: Author
    removed_by_user: NamedUser | None
    # From then on nobody can bring it back.
    gone_at: datetime
    # Whether a file of the project has its name by now. It needs a new one then.
    name_taken: bool


class RemovedFilePage(BaseModel):
    """Some of the removed files of a project, the one that was removed last first."""

    files: list[RemovedFile]
    # Whether others follow.
    more: bool
    # How many fit what was asked for.
    total: int


FilesInPage = Annotated[int, Field(ge=1, le=100)]


class ProjectStepPage(BaseModel):
    """Some of what persons did with a project itself, the newest first."""

    steps: list[ProjectStep]
    # Whether older ones follow. The number of the last one here asks for them.
    older: bool
    total: int


StepsInPage = Annotated[int, Field(ge=1, le=100)]


class ProjectHit(BaseModel):
    """A project that the search found."""

    id: UUID
    name: str
    description: str
    archived: bool


class ProjectHits(BaseModel):
    hits: list[ProjectHit]
    # Whether there are others that the answer leaves out.
    more: bool


class ThreadHit(BaseModel):
    """A thread that the search found, with its project."""

    id: UUID
    title: str
    state: ThreadState
    project_id: UUID
    project: str
    # Whether its project is in the archive.
    archived: bool


class ThreadHits(BaseModel):
    hits: list[ThreadHit]
    more: bool


class ChatHit(BaseModel):
    """A chat that the search found."""

    id: UUID
    title: str


class ChatHits(BaseModel):
    hits: list[ChatHit]
    more: bool


class Found(BaseModel):
    """What the search found, one group for each kind of thing."""

    projects: ProjectHits
    threads: ThreadHits
    chats: ChatHits


class ChatInList(BaseModel):
    """A chat with what a list says about it."""

    id: UUID
    title: str
    # Its owner.
    opened_by_user: NamedUser | None
    # When a person wrote into it last.
    last_text_at: datetime


class ChatsByAge(BaseModel):
    """How many chats each filter would show under the title that was given."""

    every: int
    today: int
    week: int
    older: int


class ChatsByWhose(BaseModel):
    """How many chats fit the title that was given, of every age."""

    own: int
    # Those of others, to which the one who asks has access.
    shared: int


class ChatPage(BaseModel):
    """Some of the chats, the one with the newest text first."""

    chats: list[ChatInList]
    # Whether others follow. The id of the last one here asks for them.
    older: bool
    by_age: ChatsByAge
    by_whose: ChatsByWhose


ChatsInPage = Annotated[int, Field(ge=1, le=100)]
HitsInGroup = Annotated[int, Field(ge=1, le=50)]
