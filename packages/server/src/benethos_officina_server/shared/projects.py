"""What is stored of the projects and their threads, as the other layers see it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TypedDict
from uuid import UUID

from benethos_officina_common.descriptions.skills import AllowedSkills
from benethos_officina_common.messaging.console import MemoryMode, Mode
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.states import (
    Author,
    HeldFor,
    ProjectFilter,
    RunState,
    ThreadFilter,
    ThreadKind,
    ThreadState,
)
from benethos_officina_common.users import Access
from benethos_officina_server.shared.places import Place
from benethos_officina_server.shared.results import StoredResult
from benethos_officina_server.shared.users import Named


class LinkFields(TypedDict):
    """A link of a project, as it is stored."""

    name: str
    address: str
    inside: bool


@dataclass(frozen=True)
class NewProject:
    """A project that is not stored yet."""

    id: UUID
    # The user who enters it.
    owner_id: UUID
    name: str
    # The name of the repository that its agents work on.
    repository: str | None = None
    # Whether the system began that repository empty. One with a remote is a clone.
    # A worker makes either one in the first run.
    makes_repository: bool = False
    description: str = ""
    # Every agent of the project gets them, behind the instructions of its type.
    instructions: str = ""
    # The branch that its threads start from. Without one that is what is checked
    # out.
    start_branch: str | None = None
    # The address of the repository at a Git server.
    remote: str | None = None
    # The product that runs there.
    git_server: GitServer | None = None
    # Whether each of its threads gets a branch with a lasting name.
    lasting_branches: bool = False
    # The type of the agent in its console, and the logical name of its model.
    # Without them the server and the type say it.
    coordinator: str | None = None
    coordinator_model: str | None = None
    # Whether its console gets notices.
    notices: bool = True
    # How many of its threads work side by side at most.
    threads_at_work: int = 3
    # The files and folders of the repository that its coordinator reads.
    papers: tuple[str, ...] = ()
    # Who confirms the result of a thread, and who answers its question.
    results: Mode = Mode.AUTO
    questions: Mode = Mode.AUTO
    # Who decides what enters its memory, and how much of it comes with a task.
    memory: MemoryMode = MemoryMode.AUTO
    pinned_size: int = 4_000
    thread_points_size: int = 2_000
    directory_size: int = 2_000
    # The bytes at which its archives count as full.
    archive_size: int = 10_000_000
    # The links to sources from outside that its agents read by name.
    links: tuple[LinkFields, ...] = ()
    # The skills that its agents may use, as far as their types allow them.
    skills: AllowedSkills = "all"


@dataclass(frozen=True, kw_only=True)
class Project(NewProject):
    owner: Named
    # To whom an access was given, and which.
    accesses: Mapping[UUID, Access] = field(default_factory=dict)
    # Whether a credential for its remote is stored.
    has_credential: bool
    # Who set it.
    credential_by_user: Named | None = None
    created_at: datetime
    # Missing unless it is archived.
    archived_at: datetime | None

    def place_for(self, by: UUID) -> Place:
        """Return the project as the place that a right of a user is about."""
        access = self.accesses.get(by)
        return Place(project_id=self.id, owner_id=self.owner_id, access=access)


@dataclass(frozen=True, kw_only=True)
class ListedProject:
    """A project with what is counted of it."""

    project: Project
    # How many of each wait for the one who reads the list, how many lines are held
    # while runs wait in them, on how many results that user decides, and in how many
    # threads any of it is.
    questions_waiting: int
    commands_waiting: int
    pauses_waiting: int
    lines_waiting: int
    results_waiting: int
    threads_waiting: int
    # On how many points for the memory that user decides.
    points_waiting: int
    # How much the archives of its memory hold.
    archive_bytes: int
    # How many runs are at work, and in how many threads.
    runs_working: int
    threads_working: int
    threads_outside: int
    # When a run was entered last.
    last_run_at: datetime | None


@dataclass(frozen=True, kw_only=True)
class WantedProjects:
    """Which projects a list holds. Without a state it leaves out the archive."""

    state: ProjectFilter | None = None
    # A part of the name or of the description. Small and large letters are the same.
    text: str = ""


@dataclass(frozen=True)
class NewThread:
    """A thread that is not stored yet."""

    id: UUID
    project_id: UUID
    title: str
    # It is unique in its project and part of the name of its branch.
    short: str
    kind: ThreadKind = ThreadKind.WORK
    opened_by: Author = Author.PERSON
    # The user, when a person opened it.
    opened_by_id: UUID | None = None


@dataclass(frozen=True, kw_only=True)
class FromChat:
    """Where a thread stopped being a chat."""

    # The place of the last run that belonged to the chat.
    after_run: int
    moved_at: datetime


@dataclass(frozen=True, kw_only=True)
class Thread(NewThread):
    state: ThreadState
    # The run behind which the others wait until somebody lets the line go on, and
    # why.
    held_by: UUID | None
    held_for: HeldFor | None
    # How many runs of a console notices began since the last text of a person.
    notice_runs: int
    # Its branch with a lasting name, once a run has left work there.
    branch: str | None
    # Missing until somebody closes the thread or asks for it, and again once the thread
    # goes on.
    result: StoredResult | None
    opened_at: datetime
    # The newest result that was taken before a person opened the thread again.
    taken_before: StoredResult | None = None
    # When the coordinator found its result right, where a person confirms each one, and
    # the run of the console in which it did.
    checked_at: datetime | None = None
    checked_in: UUID | None = None
    # Missing for a thread that was opened in its project.
    from_chat: FromChat | None = None
    # The users who opened it and who closed it.
    opened_by_user: Named | None = None
    closed_by_user: Named | None = None

    @property
    def held(self) -> bool:
        return self.held_by is not None

    @property
    def to_confirm(self) -> bool:
        """Say whether a person has to confirm the result that was checked."""
        return self.checked_at is not None and self.state == ThreadState.OPEN


@dataclass(frozen=True, kw_only=True)
class LastRun:
    """The run at the end of the line of a thread."""

    id: UUID
    place: int
    state: RunState
    opened_at: datetime


@dataclass(frozen=True, kw_only=True)
class ListedThread:
    """A thread with what is counted of it."""

    thread: Thread
    runs: int
    # How many of them wait in its line, and how many are at work.
    in_line: int
    at_work: int
    # How many of each wait there, whoever decides on them.
    questions_waiting: int
    commands_waiting: int
    pauses_waiting: int
    last_run: LastRun | None
    # The state of the last run that does not wait in the line.
    last_state: RunState | None
    # The last branch that a run of it left.
    last_branch: str | None


@dataclass(frozen=True, kw_only=True)
class WantedThreads:
    """Which threads of a project a list holds. What is missing leaves none out."""

    state: ThreadFilter | None = None
    opened_by: Author | None = None
    # A part of the title. Small and large letters are the same.
    title: str = ""


@dataclass(frozen=True, kw_only=True)
class ThreadHit:
    """A thread that a search found, with its project."""

    id: UUID
    title: str
    state: ThreadState
    project_id: UUID
    project: str
    # Whether its project is in the archive.
    archived: bool


@dataclass(frozen=True, kw_only=True)
class ThreadCounts:
    """How many threads each filter would show under the other ones."""

    by_state: Mapping[str, int]
    by_opener: Mapping[str, int]
