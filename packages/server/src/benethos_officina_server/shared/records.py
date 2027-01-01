"""What is stored, as the other layers see it."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, TypedDict
from uuid import UUID

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.skills import AllowedSkills
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messaging.console import MemoryMode, Mode
from benethos_officina_common.messaging.events import Event, WentOn
from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.messaging.turns import CompactionWish, Workplace
from benethos_officina_common.states import (
    AgentState,
    Author,
    FilePlace,
    HeldFor,
    ProjectFilter,
    RunPurpose,
    RunState,
    ThreadFilter,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.shared.files import GivenFile, StoredFile
from benethos_officina_server.shared.messages import WaitingMessage
from benethos_officina_server.shared.notices import Notice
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
    name: str
    # The name of the repository that its agents work on.
    repository: str | None = None
    # Whether the system makes that repository. A worker does so in the first run.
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
    # Whether a confirmed result moves the branch that threads start from.
    moves_start: bool = False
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
    # Where its files lie.
    files_at: FilePlace = FilePlace.SERVER
    # The links to sources from outside that its agents read by name.
    links: tuple[LinkFields, ...] = ()
    # The skills that its agents may use, as far as their types allow them.
    skills: AllowedSkills = "all"


@dataclass(frozen=True, kw_only=True)
class Project(NewProject):
    # Whether a credential for its remote is stored.
    has_credential: bool
    # Who set it.
    credential_by_user: Named | None = None
    created_at: datetime
    # Missing unless it is archived.
    archived_at: datetime | None


@dataclass(frozen=True, kw_only=True)
class ListedProject:
    """A project with what is counted of it."""

    project: Project
    # How many of each wait for a person, how many lines are held while runs wait in
    # them, on how many results a person decides, and in how many threads any of it is.
    questions_waiting: int
    commands_waiting: int
    pauses_waiting: int
    lines_waiting: int
    results_waiting: int
    threads_waiting: int
    # On how many points for the memory a person decides.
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
    # How many of each wait for a person.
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


@dataclass(frozen=True, kw_only=True)
class NewRun:
    """A run that is not stored yet."""

    id: UUID
    task: str
    state: RunState
    entered_by: Author = Author.PERSON
    # The user, when a person entered it.
    entered_by_id: UUID | None = None
    # The thread that it belongs to and its place there, counted from 1.
    thread_id: UUID
    place: int
    # A run of a console that folds the summaries up to this place into one.
    folds_to: int | None = None
    # What a person who asked for the fold wants to keep.
    keep: str | None = None
    # What it is for, when the server entered it to bring the result of its thread in.
    purpose: RunPurpose | None = None


@dataclass(frozen=True, kw_only=True)
class Run(NewRun):
    # Where it started in the repository of its project.
    start_branch: str | None
    start_commit: str | None
    # What the remote of its project pointed to then.
    remote_branch: str | None
    remote_commit: str | None
    # The first branch with work that an agent of it finished there.
    branch: str | None
    commit: str | None
    # What a run of a console leaves of itself for the later ones.
    summary: str | None
    # What a run that folds leaves in place of it, the summary of the conversation.
    conversation: str | None
    opened_at: datetime
    # The title of its thread.
    thread: str
    # The project with its name. A chat belongs to none.
    project_id: UUID | None
    project: str | None
    # The users who entered it and who stopped it.
    entered_by_user: Named | None = None
    stopped_by_user: Named | None = None
    # The user who alone sees it, since it belongs to a chat of that user.
    private_to: UUID | None = None


@dataclass(frozen=True)
class Failure:
    """Why an agent failed: the name of the error and what it said."""

    error: str
    message: str


@dataclass(frozen=True, kw_only=True)
class RunOfThread(Run):
    """A run with what a person reads of it in its thread."""

    # The result of its first agent. One that failed or was stopped has none.
    answer: str | None
    # Why its first agent failed.
    failure: Failure | None
    # What persons wrote to its agents too late, in the order of the events.
    messages_not_taken: tuple[str, ...]
    # What the server told a run of a console, in its order.
    notices: tuple[Notice, ...] = ()
    # The files of the project that its agents saved, in the order in which they did.
    files: tuple[StoredFile, ...] = ()
    # The files that went along with its task, in the order of the text.
    attachments: tuple[GivenFile, ...] = ()


@dataclass(frozen=True)
class EarlierRun:
    """What a later run of the same thread learns about a run."""

    place: int
    task: str
    state: RunState
    # The result of its first agent. One that failed or was stopped has none.
    answer: str | None
    # The branches of agents that did not finish. No later run starts at them.
    unfinished: tuple[str, ...] = ()
    entered_by: Author = Author.PERSON
    # The names of the files of the project that its agents saved.
    files: tuple[str, ...] = ()
    # Those of the files that came with its task.
    given: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunOfConsole:
    """What a later run of a console can carry of a run."""

    place: int
    task: str
    state: RunState
    entered_by: Author
    # One that failed or was stopped can have none, and so can one whose agent wrote
    # its answer alone.
    summary: str | None
    # The result of its agent, or why it failed. At most one of them is there.
    answer: str | None
    failure: Failure | None
    # What its agent used for the answer, in words. Only a chat tells that.
    used: str | None = None


@dataclass(frozen=True)
class Fold:
    """The summary of the conversation in a console, and the last run that is in it."""

    folds_to: int
    conversation: str


@dataclass(frozen=True)
class NewAgent:
    """An agent that is not stored yet."""

    id: UUID
    run_id: UUID
    parent_id: UUID | None
    type: AgentType
    # The workflow that it leads.
    workflow: Workflow | None
    # What its commands have to pass.
    check: Check | None
    # Where it works. Without one it reads the working directory of a worker.
    workplace: Workplace | None
    task: str


@dataclass(frozen=True)
class Agent(NewAgent):
    created_at: datetime
    state: AgentState
    # The number of the newest turn.
    turn: int
    # The id of the request that began the newest turn.
    turn_request: UUID | None
    # How many turns in a row began and never ended.
    lost_turns: int
    # Why the newest turn began or, between two turns, why the next one will.
    went_on: WentOn | None
    input_tokens: int
    output_tokens: int
    # The tokens of its newest request that was answered, and how many the context of
    # its model holds. They are missing as long as nobody said them.
    context_tokens: int | None
    context_window: int | None
    # The size at which its history is compacted next, as its worker said.
    compacts_at: int | None
    # What a person asked for, and whether the agent has begun with it.
    wish: CompactionWish | None
    wish_begun: bool
    # What it asks the level above, until the answer is there or it is at its end.
    question: str | None
    # The branch with the work that it did in a copy of its own, and its last commit.
    branch: str | None
    commit: str | None
    # The commands that wait for a person. They are filled in for a reader.
    commands: tuple[StoredCall, ...] = ()
    # What persons wrote to it and it did not take yet. Filled in for a reader too.
    messages: tuple[WaitingMessage, ...] = ()
    # Why it got no answer from its model and since when. Both are missing once it got
    # one. Then when it goes on by itself while it is paused.
    pause_reason: PauseReason | None = None
    paused_since: datetime | None = None
    goes_on_at: datetime | None = None
    # The users whose wish it is and who ended its last pause, as ids and for a reader.
    wish_by_id: UUID | None = None
    wish_by_user: Named | None = None
    went_on_by_id: UUID | None = None
    went_on_by_user: Named | None = None

    @property
    def turn_open(self) -> bool:
        """Whether the newest turn is still going on."""
        return self.state == AgentState.WORKING


TaskKind = Literal["turn", "close_copy", "bring_in", "remove_reading_copy"]


@dataclass(frozen=True)
class StoredTask:
    """A task for a worker, which always names an agent.

    It asks for the next turn of the agent, to close its working copy, to bring in
    the result of its thread, or to remove what its run was given to read.
    """

    id: UUID
    kind: TaskKind
    run_id: UUID
    agent_id: UUID
    workplace: Workplace | None
    # A turn that it began has ended, or none is needed any more.
    ended: bool


@dataclass(frozen=True)
class StoredCall:
    """A call of a tool that waits for something outside the turn."""

    # The agent that waits, the step with the answer of its model, and the id.
    agent_id: UUID
    step: int
    call_id: str
    # It waits for one of three: a child, the answer to a question from the level above,
    # or the verdict of a person on a command.
    child_id: UUID | None
    # Both are missing until the result is there.
    outcome: str | None
    result: str | None
    question: str | None = None
    command: str | None = None
    # What the judge said about the command.
    reason: str | None = None


@dataclass(frozen=True)
class StoredEvent:
    """An event and its place in the order in which the server stored them."""

    position: int
    event: Event
    # The user whose message, answer or verdict it tells of.
    by_user: Named | None = None
