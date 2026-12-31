"""The task for a worker and the requests it makes in a turn.

A turn is one stretch of work of an agent, done by one worker. A step is one
message between the agent and its model. The server stores a step and does
not look inside.

Every request here is safe to repeat. The same request gives the same answer.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from benethos_officina_common.descriptions.agent_types import (
    AgentType,
    MemoryReach,
    Tool,
)
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.chats import Talk
from benethos_officina_common.messaging.console import ConsoleBriefing
from benethos_officina_common.messaging.events import (
    BranchLeftData,
    BranchStoredData,
    Commit,
    CopyKeptData,
    Count,
    Keep,
    Number,
    UtcTime,
    WentOn,
)
from benethos_officina_common.messaging.files import FileOfTask
from benethos_officina_common.messaging.memory import MarkedKind
from benethos_officina_common.messaging.outcomes import Ends
from benethos_officina_common.messaging.skills import SkillInList
from benethos_officina_common.messaging.tree import CallResults
from benethos_officina_common.texts import (
    MAX_FILES_IN_WORDS,
    MAX_MESSAGE,
    MAX_NAMES,
    AnyBranch,
    BoundedText,
    BranchName,
    GivenId,
    LanguageName,
    LongText,
    Names,
    PageAddress,
    RemoteAddress,
    RepositoryName,
    TextWithFiles,
)

# NATS carries messages of up to 1 MiB. A step travels as base64, which is a
# third longer.
MAX_STEP: Final = 700_000
# In characters. The instructions of a project go to an agent with every turn.
MAX_INSTRUCTIONS: Final = 4_000
MAX_RECORD: Final = 6_000
# So much more a record can hold when its thread began as a chat that was summed up.
MAX_CHAT_SUMMARY: Final = 6_000

Instructions = Annotated[BoundedText, Field(max_length=MAX_INSTRUCTIONS)]


class Remote(Message):
    """The repository at a Git server that a project works with."""

    address: RemoteAddress
    # The branch that the project starts from. Without one it is the one that the
    # remote names itself.
    branch: BranchName | None


class RemoteState(Message):
    """What a branch of the remote pointed to when a worker fetched it."""

    branch: AnyBranch
    commit: Commit


class Source(Message):
    """The repository of a run in a project, and where in it the run starts."""

    # A folder below the folder of repositories of the worker.
    repository: RepositoryName
    # A branch of that folder. Without one the run starts at the remote, and when there
    # is none at what is checked out.
    branch: BranchName | None
    # Missing until a worker has looked it up. All agents of a run start from it.
    commit: Commit | None
    # The branch of the thread, when it gets one with a lasting name.
    thread_branch: BranchName | None
    remote: Remote | None
    # Whether a worker makes the repository when it is not there yet.
    make: bool = False
    # A file with more bytes is not committed. Without a number there is no limit.
    largest_file: Annotated[int, Field(gt=0)] | None = None
    # The branch that the threads of the project start from. Without one it is what is
    # checked out. It counts only without a remote.
    start_branch: BranchName | None = None


class Workplace(Message):
    """The folder of an agent at the worker, in which it changes files.

    It is known by the agent that it was made for. Others can work in it too.
    """

    owner: UUID
    # Whether it holds a working copy, which is a clone of a repository. A project
    # without a repository gives none.
    has_copy: bool = True
    # The owner of the workplace whose copy its own was made from. Without one it was
    # made from the repository of the run.
    origin: UUID | None
    # The commit in the repository of the run with which the copy begins. Without one
    # that is the start of the run, or the last commit of the copy above.
    start: Commit | None = None
    # Whether what changes in it is stored as a branch. Otherwise it goes with it.
    keeps_work: bool = True


class Task(Message):
    """The server asks for the next turn of an agent."""

    kind: Literal["turn"] = "turn"
    id: UUID
    run_id: UUID
    agent_id: UUID
    # Without one the run works on the directory that the worker was started on.
    source: Source | None
    # Where the agent works. Without one it only reads: the files at the start of
    # the run when there is a source, and otherwise the directory of the worker.
    workplace: Workplace | None


class CloseCopy(Message):
    """The server asks a worker to store the work in a copy and to remove it.

    The agent of the copy is at its end. The task is no turn and asks no model.
    """

    kind: Literal["close_copy"] = "close_copy"
    id: UUID
    run_id: UUID
    source: Source | None
    workplace: Workplace


class BringIn(Message):
    """The server asks a worker to bring a confirmed result into the start of threads.

    The task is no turn and asks no model.
    """

    kind: Literal["bring_in"] = "bring_in"
    id: UUID
    run_id: UUID
    source: Source
    # The branch that threads start from. Without one it is what is checked out.
    start_branch: BranchName | None
    # What the thread left, or what an agent made of it and the start.
    commit: Commit
    # What the thread left, when nobody has looked yet at what the agent made of it.
    joins: Commit | None = None
    # Whether a second agent looks at it in any case. It counts only with ``joins``.
    in_doubt: bool = False
    # Whether the files that are checked out go along. Otherwise a branch that is
    # checked out stays.
    with_files: bool


class RemoveReadingCopy(Message):
    """The server asks a worker to remove the files that a run was given to read.

    The run has ended. The task is no turn and asks no model.
    """

    kind: Literal["remove_reading_copy"] = "remove_reading_copy"
    id: UUID
    run_id: UUID


class PackRepository(Message):
    """The server asks a worker to pack the files of a repository for a person.

    It is about the commit at which a new thread would start now. For a project with a
    remote that is what was fetched last, since the worker gets no credential here. The
    task is no turn and asks no model. It belongs to no run.
    """

    kind: Literal["pack_repository"] = "pack_repository"
    id: UUID
    # It names no commit. The worker looks up where it is, as for a new run.
    source: Source
    # A larger pack is not sent.
    most_bytes: Number


class PersonMessage(Message):
    """What a person writes to an agent while its run goes on."""

    id: UUID
    # The files that came with it stand behind the text.
    text: Annotated[TextWithFiles, Field(max_length=MAX_MESSAGE + MAX_FILES_IN_WORDS)]
    time: UtcTime


PersonMessages = Annotated[tuple[PersonMessage, ...], Field(max_length=MAX_NAMES)]


class CompactionWish(Message):
    """A person asks an agent to compact its history before its next request."""

    id: UUID
    # What the summary has to keep, in the words of the person.
    keep: Keep | None
    time: UtcTime


# A mark is what the history of an agent begins with once it was compacted. The messages
# of the compaction itself stand before it. They belong to no mark when it failed or its
# worker was lost.
StepSort = Literal["message", "compaction", "mark"]


class Step(Message):
    """One message of the conversation, or a mark. The first one has the number 1."""

    number: Number
    sort: StepSort = "message"
    message: Annotated[bytes, Field(min_length=1, max_length=MAX_STEP)]


class BeginTurn(Message):
    """A worker that took a task asks for the turn."""

    # The worker makes a new one for each task it takes.
    id: UUID
    task: Task


class TypeChoice(Message):
    """A type as an agent sees it that chooses one to spawn."""

    name: GivenId
    description: BoundedText
    # What such an agent can use. The one that chooses is told what follows from it.
    tools: tuple[Tool, ...] = ()
    # How far it reads in the memory.
    memory: MemoryReach = "none"


class WorkflowChoice(Message):
    """A workflow as an agent sees it that chooses one."""

    name: GivenId
    description: BoundedText
    # The type of the agent that leads it.
    lead: GivenId


class Briefing(Message):
    """The turn began. This is what the worker needs for it."""

    outcome: Literal["begun"] = "begun"
    turn: Number
    # Why the agent goes on. A first turn has no reason.
    went_on: WentOn | None
    type: AgentType
    # What every agent is told about the system, in front of the text of its type.
    system: Annotated[BoundedText, Field(min_length=1)] | None = None
    # What an agent of this type is told about the memory.
    memory: Annotated[BoundedText, Field(min_length=1)] | None = None
    # The kinds of points that are in use. Empty when the agent marks none.
    point_kinds: tuple[MarkedKind, ...] = ()
    task: TextWithFiles
    # What a person sent with it. Missing once the first step is stored.
    files: tuple[FileOfTask, ...] = ()
    # The day on which the agent begins, with its zone. Missing once the first step is
    # stored. In a chat it comes with every turn.
    today: Annotated[BoundedText, Field(min_length=1)] | None = None
    # What comes with it from the levels of the memory above the agent. Missing once the
    # first step is stored.
    from_memory: Annotated[LongText, Field(min_length=1)] | None = None
    # The project of the run, when it has one.
    project_id: UUID | None
    # What holds for every agent of the project.
    instructions: Instructions | None
    # What holds for every agent of every project. The project counts where they differ.
    writing_rules: Instructions | None = None
    # The language in which the agent answers a person. Missing when its type talks to
    # none.
    answer_language: LanguageName | None = None
    # What the earlier runs of the thread were asked and answered. The first agent
    # of a run gets it.
    record: (
        Annotated[BoundedText, Field(max_length=MAX_RECORD + MAX_CHAT_SUMMARY)] | None
    )
    # The branch with a lasting name that gets the work of the run, when its thread
    # has one.
    thread_branch: BranchName | None
    # Whether its project has no repository.
    lacks_repository: bool
    # The most bytes of a file that is committed. Without a number there is no limit.
    largest_file: Annotated[int, Field(gt=0)] | None = None
    # The folder of the files of its project below the one that the worker was started
    # with. Missing when the server keeps them.
    files_folder: RepositoryName | None = None
    # The numbers of the last stored step and event of the agent.
    last_step: Count
    last_seq: Count
    # The number of the newest mark. The history begins with it. It is 0 without one.
    newest_mark: Count = 0
    # A task that is not reported as in progress for this many seconds goes
    # to another worker.
    confirm_within: Annotated[float, Field(gt=0)]
    # The most requests to a model in this turn.
    max_requests: Annotated[int, Field(ge=1)]
    # The types that the agent may spawn.
    spawns: tuple[TypeChoice, ...]
    # The skills that it may use. It gets the tools to load one when there are any.
    skills: tuple[SkillInList, ...] = ()
    # The workflows that the agent may name when it spawns.
    workflows: tuple[WorkflowChoice, ...]
    # The one that it leads itself.
    workflow: Workflow | None
    # What its commands have to pass.
    check: Check | None
    # The results of the calls that waited last, once all are there.
    results: CallResults | None
    # What an agent of the console of a project gets.
    console: ConsoleBriefing | None
    # What an agent gets that answers in a chat. It comes with every turn, and no step
    # holds it.
    talk: Talk | None = None
    # What the agent has to say at its end, when the server acts on it.
    ends: Ends | None = None
    # What waits to be put before the next request to the model.
    messages: PersonMessages
    # Asked for by a person and not met yet.
    wish: CompactionWish | None = None


class NothingToDo(Message):
    """The task needs no turn any more. The worker drops it."""

    outcome: Literal["nothing"] = "nothing"


class GiveTurnBack(Message):
    """A worker that is stopped ends its turn, so that another goes on.

    The answer is that the turn is over, also when it was so before, or that the server
    has not read every event of the turn yet.
    """

    agent_id: UUID
    # The id of the request that began the turn. The worker can be stopped
    # before it knows the number.
    begun_by: UUID
    # The number of the last event that the worker reported. Without it the turn is over
    # at once, and the server drops the events that it reads later.
    last_seq: Count | None = None


class EventsOnTheWay(Message):
    """The turn is still open, since not every event of it is read. Ask again."""

    outcome: Literal["on_the_way"] = "on_the_way"


class StartFound(Message):
    """A worker has looked up where a run starts, before it makes a copy."""

    agent_id: UUID
    turn: Number
    # Missing when no branch was named and none is checked out.
    branch: AnyBranch | None
    commit: Commit
    # What it fetched before. Missing for a project without a remote.
    remote: RemoteState | None


class StartKept(Message):
    """The run starts here. The first worker that found a start has set it."""

    outcome: Literal["kept"] = "kept"
    commit: Commit


class CopyClosed(Message):
    """A worker has closed a copy, or has given up to close it."""

    # The id of the task that asked for it.
    task: UUID
    owner: UUID
    # Missing when nothing was changed or the work could not be stored.
    branch: BranchStoredData | None
    # What stays of a copy that could not be closed.
    kept: CopyKeptData | None
    # The branches of agents below that the work in the copy does not hold.
    left: Annotated[tuple[BranchLeftData, ...], Field(max_length=MAX_NAMES)] = ()


class BroughtIn(Message):
    """A worker says what became of a confirmed result."""

    # The id of the task that asked for it.
    task: UUID
    # "to_check" says that a second agent has to look at what the first one did, and
    # "lost" that the work of the thread is not in it.
    state: Literal["brought_in", "beside", "in_use", "failed", "to_check", "lost"]
    # The branch that threads start from. Missing when it was not found.
    branch: AnyBranch | None
    # Only with "to_check": where that branch is, and the files that differ from what
    # Git does by itself. A long list is cut.
    start: Commit | None = None
    files: Names = ()


class Noted(Message):
    outcome: Literal["noted"] = "noted"


class AddStep(Message):
    """A worker asks to store the next step of its turn."""

    agent_id: UUID
    turn: Number
    step: Step
    # The ids of the messages of a person that the step holds. They are handed out
    # until a step names them.
    takes: Annotated[tuple[UUID, ...], Field(max_length=MAX_NAMES)]
    # The wish of a person that the compaction meets which begins with this step. From
    # then on nobody takes it back.
    meets: UUID | None = None


class StepStored(Message):
    outcome: Literal["stored"] = "stored"
    # What waits to be put before the next request to the model.
    messages: PersonMessages
    # Asked for by a person and not met yet.
    wish: CompactionWish | None = None


class ReadSteps(Message):
    """A worker asks for the steps after a number."""

    agent_id: UUID
    after: Count


class StepsPage(Message):
    """Steps in their order, as many as one message holds."""

    outcome: Literal["page"] = "page"
    steps: tuple[Step, ...]


class FindPage(Message):
    """A worker asks whether a search of the run returned a page."""

    agent_id: UUID
    turn: Number
    # Without the part that names a place in the page.
    address: PageAddress


class PageLookedUp(Message):
    outcome: Literal["looked_up"] = "looked_up"
    found: bool


AnyTask = Annotated[
    Task | CloseCopy | BringIn | RemoveReadingCopy | PackRepository,
    Field(discriminator="kind"),
]
# What reads a message of the queue.
ANY_TASK: TypeAdapter[AnyTask] = TypeAdapter(AnyTask)

_BY_OUTCOME = Field(discriminator="outcome")
BeginTurnAnswer = Annotated[Briefing | NothingToDo | Refused, _BY_OUTCOME]
GiveTurnBackAnswer = Annotated[TurnOver | EventsOnTheWay | Refused, _BY_OUTCOME]
StartFoundAnswer = Annotated[StartKept | TurnOver | Refused, _BY_OUTCOME]
CopyClosedAnswer = Annotated[Noted | Refused, _BY_OUTCOME]
BroughtInAnswer = Annotated[Noted | Refused, _BY_OUTCOME]
AddStepAnswer = Annotated[StepStored | TurnOver | Refused, _BY_OUTCOME]
ReadStepsAnswer = Annotated[StepsPage | Refused, _BY_OUTCOME]
FindPageAnswer = Annotated[PageLookedUp | TurnOver | Refused, _BY_OUTCOME]

# What reads the answers to each request.
BEGIN_TURN_ANSWER: TypeAdapter[BeginTurnAnswer] = TypeAdapter(BeginTurnAnswer)
GIVE_TURN_BACK_ANSWER: TypeAdapter[GiveTurnBackAnswer] = TypeAdapter(GiveTurnBackAnswer)
START_FOUND_ANSWER: TypeAdapter[StartFoundAnswer] = TypeAdapter(StartFoundAnswer)
COPY_CLOSED_ANSWER: TypeAdapter[CopyClosedAnswer] = TypeAdapter(CopyClosedAnswer)
BROUGHT_IN_ANSWER: TypeAdapter[BroughtInAnswer] = TypeAdapter(BroughtInAnswer)
ADD_STEP_ANSWER: TypeAdapter[AddStepAnswer] = TypeAdapter(AddStepAnswer)
READ_STEPS_ANSWER: TypeAdapter[ReadStepsAnswer] = TypeAdapter(ReadStepsAnswer)
FIND_PAGE_ANSWER: TypeAdapter[FindPageAnswer] = TypeAdapter(FindPageAnswer)
