"""The database and the connections that the tests of the server share."""

from __future__ import annotations

import asyncio
import inspect
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from functools import partial
from itertools import count
from typing import Any, Protocol
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import ASGITransport, AsyncClient
from nats.aio.client import Client
from nats.js.errors import NotFoundError

from benethos_officina_common.descriptions.agent_types import (
    CONSOLE_TOOLS,
    MEMORY_TOOLS,
    AgentType,
    MemoryReach,
)
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.console import (
    AddLink,
    AskConsole,
    ConsoleAnswer,
    ConsoleBriefing,
    ConsoleRequest,
    Done,
    RemoveLink,
)
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFailedData,
    AgentFinished,
    AgentFinishedData,
    AgentPaused,
    AgentStarted,
    AgentStartedData,
    AgentWaits,
    AgentWaitsData,
    BranchStored,
    BranchStoredData,
    Event,
    ModelRequested,
    ModelRequestedData,
    ModelResponded,
    ModelRespondedData,
    WaitingCall,
)
from benethos_officina_common.messaging.memory import (
    AskMemory,
    Evidence,
    MarkPoint,
    MemoryRequest,
    PointKind,
)
from benethos_officina_common.messaging.outcomes import Outcome
from benethos_officina_common.messaging.subjects import tasks_stream
from benethos_officina_common.messaging.tree import (
    Accepted,
    Answer,
    NotAllowed,
    Question,
    SendMessage,
    SpawnAgent,
)
from benethos_officina_common.messaging.turns import (
    AnyTask,
    BeginTurn,
    Briefing,
    BringIn,
    CloseCopy,
    CopyClosed,
    NothingToDo,
    PackRepository,
    RemoveReadingCopy,
    Task,
)
from benethos_officina_common.states import (
    PointLevel,
    PointState,
    RunState,
    ThreadKind,
)
from benethos_officina_common.texts import cut_text
from benethos_officina_server.data.messaging.connection import connect
from benethos_officina_server.data.messaging.stream import create_stream, stream_name
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.domain.catalog import DIRECTORY_TYPE, Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.leaving import ChatsLeftBehind
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.by_person import MemoryByPerson, NewEntry
from benethos_officina_server.domain.memory.own import PointLimits
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.projects.credentials import Credentials, Seal
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.files_in_archive import EveryFile
from benethos_officina_server.domain.projects.folders_and_links import FoldersAndLinks
from benethos_officina_server.domain.projects.histories import Histories
from benethos_officina_server.domain.projects.listing import Lists
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.skills import SkillLists
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import Agent, AgentState, StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.system import System
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.pauses import Pauses
from benethos_officina_server.domain.tree.tree import Limits, Tree
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.tree.wishes import Wishes
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.skills import SkillsOfAgents
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.sessions import SessionLimits
from benethos_officina_server.domain.workers import Workers
from benethos_officina_server.shared.memory import Change, NewPoint, Point
from benethos_officina_server.shared.records import LinkFields, Run, Thread
from benethos_officina_server.web.app import create_app
from benethos_officina_server.web.who_asks import SignIn
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.connection.opening import connect as connect_worker
from given_messages import given

MakeEvent = Callable[..., Event]
BeginRun = Callable[..., Awaitable[UUID]]
Start = Callable[..., Awaitable[Task]]
Working = Callable[..., Awaitable[UUID]]


class AsUser(Protocol):
    """Let a part of the server act for the user of a test."""

    def __call__[Part](self, part: Part) -> Part: ...


@pytest.fixture(scope="session")
def tables(postgres_url: str) -> str:
    """The address of the shared database with its tables."""
    upgrade(postgres_url)
    return postgres_url


@pytest.fixture
async def database(tables: str) -> AsyncIterator[Database]:
    """The shared database without any run."""
    with psycopg.connect(tables) as connection:
        connection.execute(
            "TRUNCATE settings_for_all, projects, credentials, files, files_of_texts,"
            " file_parts, repository_packs, repository_pack_parts, directories,"
            " threads, runs, agents, steps, tasks, calls, person_messages,"
            " notices, answered_requests, events, points, point_changes, users,"
            " sessions, tokens, sign_ins, apps, recovery_codes, devices,"
            " project_changes"
        )
    database = Database(tables)
    yield database
    await database.close()


@pytest.fixture
def as_user(signed_in: Any) -> AsUser:
    """Name the user of the test in each call that says who acts and names no one."""
    user = signed_in.user_id or uuid4()

    def act[Part](part: Part) -> Part:
        for name, method in inspect.getmembers(part, inspect.ismethod):
            by = inspect.signature(method).parameters.get("by")
            if by is not None and not name.startswith("_"):
                setattr(part, name, partial(method, by=user))
        return part

    return act


@pytest.fixture
def stored_runs(database: Database, as_user: AsUser) -> StoredRuns:
    return as_user(StoredRuns(database))


@pytest.fixture
def live(stored_runs: StoredRuns, as_user: AsUser) -> Live:
    return as_user(Live(stored_runs))


@pytest.fixture
def published() -> list[Task]:
    """The tasks for a turn that reached the queue."""
    return []


@pytest.fixture
def to_close() -> list[CloseCopy]:
    """The tasks to close a copy that reached the queue."""
    return []


@pytest.fixture
def to_remove() -> list[RemoveReadingCopy]:
    """The tasks to remove what a run was given to read that reached the queue."""
    return []


@pytest.fixture
def to_bring_in() -> list[BringIn]:
    """The tasks to bring in the result of a thread that reached the queue."""
    return []


@pytest.fixture
def told_stopped() -> list[UUID]:
    """The agents of whose stop a worker was told."""
    return []


@pytest.fixture
def tasks(
    database: Database,
    told_stopped: list[UUID],
    published: list[Task],
    to_close: list[CloseCopy],
    to_remove: list[RemoveReadingCopy],
    to_bring_in: list[BringIn],
) -> Tasks:
    class Queue:
        async def publish(self, task: AnyTask) -> None:
            match task:
                case CloseCopy():
                    to_close.append(task)
                case BringIn():
                    to_bring_in.append(task)
                case RemoveReadingCopy():
                    to_remove.append(task)
                case _:
                    published.append(task)

        async def tell_stopped(self, agent_id: UUID) -> None:
            told_stopped.append(agent_id)

    return Tasks(database, Queue())


@pytest.fixture
def skills(database: Database, catalog: Catalog) -> SkillsOfAgents:
    return SkillsOfAgents(database, catalog)


@pytest.fixture
def catalog() -> Catalog:
    """The type of the root of a run, others that it may spawn, and a workflow."""

    def kind(name: str, *spawns: str) -> AgentType:
        return given(
            AgentType,
            name=name,
            description=f"Works as {name}.",
            model="default",
            tools=("read_file",),
            spawns=spawns,
            instructions="Read what the task needs.",
        )

    return Catalog(
        [
            kind("dispatcher", "helper", "reader"),
            kind("reader", "helper", "reader", "change-reviewer"),
            kind("helper"),
            kind("lead", "engineer", "reader"),
            # Its type says more than an agent of a console gets.
            kind("coordinator", "helper").model_copy(
                update={
                    "model": "strong",
                    "tools": ("read_file", "write_file", *sorted(CONSOLE_TOOLS)),
                    "workplace": "own",
                    "network": True,
                }
            ),
            # Its type says more than an agent of a chat gets.
            kind("chat-partner", "helper").model_copy(
                update={
                    "tools": (
                        "read_file",
                        "search_web",
                        "read_page",
                        "read_project_file",
                        "run_command",
                    ),
                    "workplace": "own",
                    "network": True,
                    "memory": "all",
                }
            ),
            kind("engineer", "engineer", "change-reviewer", "reader").model_copy(
                update={
                    "tools": ("read_file", "run_command"),
                    "workplace": "own",
                    "network": True,
                    "remote": True,
                    "checks": "careful",
                }
            ),
            kind("change-reviewer", "engineer").model_copy(
                update={"workplace": "parent"}
            ),
        ],
        [
            Workflow(
                name="read-twice",
                description="For hard questions.",
                lead="reader",
                instructions="Read everything twice.",
            )
        ],
        [
            Check(
                name="careful",
                description="Lets nothing pass by itself.",
                allow=(),
                refuse=("sudo .*",),
                judge="default",
                person=True,
                instructions="Judge the command.",
            )
        ],
    )


@pytest.fixture
def projects(
    database: Database,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
    as_user: AsUser,
) -> Projects:
    return as_user(Projects(database, live, tasks, catalog, ["git.test:3000"]))


@pytest.fixture
def credentials(database: Database, live: Live, as_user: AsUser) -> Credentials:
    """The credentials for the remotes, sealed with a key of this test."""
    return as_user(Credentials(database, live, Seal(secrets.token_bytes(32))))


@pytest.fixture
def files(database: Database, live: Live, as_user: AsUser) -> Files:
    return as_user(Files(database, live))


@pytest.fixture
def removed_files(database: Database, live: Live, as_user: AsUser) -> RemovedFiles:
    return as_user(RemovedFiles(database, live))


@pytest.fixture
def to_pack() -> list[PackRepository]:
    """The tasks to pack a repository that reached the queue."""
    return []


@pytest.fixture
def packs(
    database: Database,
    live: Live,
    to_pack: list[PackRepository],
    as_user: AsUser,
) -> RepositoryPacks:
    class Queue:
        async def publish(self, task: AnyTask) -> None:
            assert isinstance(task, PackRepository)
            to_pack.append(task)

    return as_user(RepositoryPacks(database, live, Queue()))


@pytest.fixture
def folders_and_links(
    database: Database, live: Live, as_user: AsUser
) -> FoldersAndLinks:
    return as_user(FoldersAndLinks(database, live))


@pytest.fixture
def threads(
    database: Database, live: Live, tasks: Tasks, catalog: Catalog, as_user: AsUser
) -> Threads:
    return as_user(Threads(database, live, tasks, catalog))


@pytest.fixture
def chats(
    database: Database, live: Live, tasks: Tasks, catalog: Catalog, as_user: AsUser
) -> Chats:
    return as_user(Chats(database, live, tasks, catalog))


@pytest.fixture
async def console(projects: Projects, threads: Threads) -> UUID:
    """The console of a project that has no other thread."""
    project = await projects.enter("yard", "Yard")
    (thread,) = await threads.of_project(project.id)
    return thread.id


@pytest.fixture
def runs(
    database: Database, live: Live, tasks: Tasks, catalog: Catalog, as_user: AsUser
) -> Runs:
    return as_user(Runs(database, live, tasks, catalog))


@pytest.fixture
def summaries(request: pytest.FixtureRequest) -> SummarySizes:
    """How long the texts of a coordinator can be. A test can name other sizes."""
    return getattr(request, "param", SummarySizes())


@pytest.fixture
def turns(
    database: Database,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
    summaries: SummarySizes,
) -> Turns:
    return Turns(
        database,
        live,
        tasks,
        catalog,
        confirm_within=30,
        max_requests=50,
        summaries=summaries,
    )


@pytest.fixture
def tree(database: Database, live: Live, tasks: Tasks, catalog: Catalog) -> Tree:
    return Tree(database, live, tasks, catalog, Limits(agents=5, depth=3))


@pytest.fixture
def messages(database: Database, live: Live, tasks: Tasks, as_user: AsUser) -> Messages:
    return as_user(Messages(database, live, tasks, questions_per_agent=3))


@pytest.fixture
def wishes(database: Database, live: Live, as_user: AsUser) -> Wishes:
    return as_user(Wishes(database, live))


@pytest.fixture
def pauses(database: Database, live: Live, tasks: Tasks, as_user: AsUser) -> Pauses:
    return as_user(Pauses(database, live, tasks))


@pytest.fixture
def verdicts(database: Database, live: Live, tasks: Tasks, as_user: AsUser) -> Verdicts:
    return as_user(Verdicts(database, live, tasks))


@pytest.fixture
def console_requests(
    database: Database,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
    summaries: SummarySizes,
) -> Console:
    return Console(database, live, tasks, catalog, summaries)


@pytest.fixture
def memory(database: Database, live: Live) -> Memory:
    """The memory. An agent marks at most three points in a turn."""
    return Memory(database, live, PointLimits(in_a_turn=3))


@pytest.fixture
def closing(database: Database, live: Live, tasks: Tasks, catalog: Catalog) -> Closing:
    return Closing(database, live, tasks, catalog)


@pytest.fixture
def results(
    database: Database, live: Live, tasks: Tasks, catalog: Catalog, as_user: AsUser
) -> Results:
    return as_user(Results(database, live, tasks, catalog))


@pytest.fixture
def events(
    database: Database,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
    summaries: SummarySizes,
) -> Events:
    return Events(database, live, tasks, catalog, summaries)


@pytest.fixture
def begin_run(projects: Projects, threads: Threads) -> BeginRun:
    """Start a run in a project of its own with a repository. Return its id."""
    numbers = count(1)

    async def begin(task: str, kind: str | None = None) -> UUID:
        name = f"alone-{next(numbers)}"
        project = await projects.enter(name, name)
        thread = await threads.open(project.id, "The only one", None)
        return await threads.enter(thread.id, task, kind)

    return begin


@pytest.fixture
async def line(projects: Projects, threads: Threads) -> str:
    """The address at which runs are entered in the line of one thread."""
    project = await projects.enter("line", "Line")
    return f"/api/threads/{(await threads.open(project.id, 'Line', None)).id}/runs"


@pytest.fixture
def start(begin_run: BeginRun, tasks: Tasks, published: list[Task]) -> Start:
    """Start a run and return its first task."""

    async def start(task: str = "a task", kind: str | None = None) -> Task:
        run_id = await begin_run(task, kind)
        await tasks.publish()
        assert published[-1].run_id == run_id
        return published[-1]

    return start


@pytest.fixture
def working(start: Start, turns: Turns) -> Working:
    """Start a run, begin the first turn of its agent and return its id."""

    async def begin(task: str = "a task") -> UUID:
        first = await start(task)
        await turns.begin(BeginTurn(id=uuid4(), task=first))
        return first.run_id

    return begin


@pytest.fixture
async def nats_client(
    nats_address: str, nats_server: tuple[str, str], subject_prefix: str
) -> AsyncIterator[Client]:
    """The connection of the server. The streams of the test go at the end."""
    async with connect(nats_address, *nats_server) as client:
        yield client
        for name in (stream_name(subject_prefix), tasks_stream(subject_prefix)):
            with suppress(NotFoundError):
                await client.jetstream().delete_stream(name)


@pytest.fixture
async def stream(nats_client: Client, subject_prefix: str) -> str:
    """The name of the stream of the test."""
    return await create_stream(nats_client, subject_prefix, max_bytes=1024 * 1024)


@pytest.fixture
async def worker(
    nats_address: str, nats_worker: tuple[str, str], subject_prefix: str
) -> AsyncIterator[WorkerConnection]:
    async with connect_worker(
        nats_address, *nats_worker, subject_prefix, timeout=2
    ) as connection:
        yield connection


@pytest.fixture
def make_event(published: list[Task]) -> MakeEvent:
    """Build an event of a kind for the root agent of a run."""

    def make(
        run_id: UUID, seq: int, kind: str = "model_requested", turn: int = 1
    ) -> Event:
        roots = {task.run_id: task.agent_id for task in published}
        frame: dict[str, Any] = {
            "id": uuid4(),
            "run_id": run_id,
            "agent_id": roots.get(run_id) or uuid4(),
            "turn": turn,
            "seq": seq,
            "time": datetime.now(UTC),
        }
        match kind:
            case "agent_started":
                started = given(
                    AgentStartedData,
                    agent="reader",
                    model="small",
                    task=cut_text("a task"),
                    record=None,
                )
                return AgentStarted(**frame, data=started)
            case "agent_finished":
                finished = AgentFinishedData(
                    result=cut_text("done"), requests=1, input_tokens=2, output_tokens=3
                )
                return AgentFinished(**frame, data=finished)
            case "agent_failed":
                failed = AgentFailedData(error="Error", message=cut_text("broken"))
                return AgentFailed(**frame, data=failed)
        return ModelRequested(**frame, data=given(ModelRequestedData, request=seq))

    return make


class Family:
    """The agents of one run, moved by hand as their workers would."""

    def __init__(
        self,
        root: Task,
        turns: Turns,
        tree: Tree,
        messages: Messages,
        events: Events,
        tasks: Tasks,
        published: list[Task],
        reader: StoredRuns,
    ) -> None:
        self.root = root.agent_id
        self.run_id = root.run_id
        self._turns = turns
        self._tree = tree
        self._messages = messages
        self._events = events
        self._tasks = tasks
        self._published = published
        self._reader = reader
        self._turn: dict[UUID, int] = {}
        self._seq: dict[UUID, int] = {}

    async def begin(self, agent_id: UUID) -> Briefing | NothingToDo:
        """Begin a turn with the newest task of an agent."""
        await self._tasks.publish()
        task = [one for one in self._published if one.agent_id == agent_id][-1]
        briefing = await self._turns.begin(BeginTurn(id=uuid4(), task=task))
        if isinstance(briefing, Briefing):
            self._turn[agent_id] = briefing.turn
            self._seq[agent_id] = briefing.last_seq
        return briefing

    async def new_tasks(self) -> set[UUID]:
        """Publish what is stored. Return the agents that got a task by it."""
        before = len(self._published)
        await self._tasks.publish()
        return {task.agent_id for task in self._published[before:]}

    async def spawn(
        self, call_id: str, kind: str = "helper", by: UUID | None = None, **other: Any
    ) -> Accepted | NotAllowed | TurnOver:
        parent = by or self.root
        fields = self._call(parent, call_id, 2) | {
            "type": kind,
            "task": f"part {call_id}",
            "workflow": None,
            "begins_from": None,
        }
        return await self._tree.spawn(SpawnAgent(**fields | other))

    def turn_of(self, agent_id: UUID) -> int:
        return self._turn[agent_id]

    def _call(self, agent_id: UUID, call_id: str, step: int) -> dict[str, Any]:
        turn = self._turn[agent_id]
        return {"agent_id": agent_id, "turn": turn, "step": step, "call_id": call_id}

    async def ask(
        self,
        agent_id: UUID,
        question: str = "Why?",
        call_id: str = "ask",
        step: int = 2,
    ) -> Accepted | NotAllowed | TurnOver:
        call = self._call(agent_id, call_id, step)
        return await self._messages.send(
            SendMessage(**call, message=Question(text=question, tried="Nothing."))
        )

    async def answer(
        self,
        parent_id: UUID,
        child_id: UUID,
        answer: str = "So.",
        call_id: str = "answer",
    ) -> Accepted | NotAllowed | TurnOver:
        call = self._call(parent_id, call_id, 4)
        return await self._messages.send(
            SendMessage(**call, message=Answer(to=child_id, text=answer))
        )

    def _frame(self, agent_id: UUID) -> dict[str, Any]:
        self._seq[agent_id] += 1
        return {
            "id": uuid4(),
            "run_id": self.run_id,
            "agent_id": agent_id,
            "turn": self._turn[agent_id],
            "seq": self._seq[agent_id],
            "time": datetime.now(UTC),
        }

    async def wait(self, *call_ids: str, agent_id: UUID | None = None) -> None:
        calls = tuple(
            WaitingCall(call_id=one, tool="a_tool", waits_for="result")
            for one in call_ids
        )
        frame = self._frame(agent_id or self.root)
        await self._events.take(AgentWaits(**frame, data=AgentWaitsData(calls=calls)))

    async def requested(self) -> None:
        data = given(ModelRequestedData, request=2)
        await self._events.take(ModelRequested(**self._frame(self.root), data=data))

    async def answered(self) -> None:
        data = given(
            ModelRespondedData,
            text=cut_text(""),
            tools=(),
            tools_cut=False,
            input_tokens=7,
            output_tokens=3,
            cache_read_tokens=0,
            cache_write_tokens=0,
            thinking_tokens=0,
            context_window=100,
        )
        await self._events.take(ModelResponded(**self._frame(self.root), data=data))

    async def finish(
        self, agent_id: UUID, result: str = "done", outcome: Outcome | None = None
    ) -> None:
        data = AgentFinishedData(
            result=cut_text(result),
            requests=1,
            input_tokens=2,
            output_tokens=3,
            outcome=outcome,
        )
        await self._events.take(AgentFinished(**self._frame(agent_id), data=data))

    async def fail(self, agent_id: UUID) -> None:
        data = AgentFailedData(error="Error", message=cut_text("broken"))
        await self._events.take(AgentFailed(**self._frame(agent_id), data=data))

    async def pause(self, agent_id: UUID | None = None) -> None:
        """End the turn of an agent as its worker does when the provider is away."""
        data = AgentFailedData(error="ModelServerError", message=cut_text("away"))
        frame = self._frame(agent_id or self.root)
        await self._events.take(AgentPaused(**frame, data=data))

    async def agents(self) -> list[Agent]:
        return await self._reader.agents(self.run_id)

    async def children(self) -> list[UUID]:
        return [one.id for one in await self.agents() if one.parent_id is not None]

    async def state(self, agent_id: UUID | None = None) -> AgentState:
        wanted = agent_id or self.root
        return next(one.state for one in await self.agents() if one.id == wanted)


Work = Callable[[UUID], Awaitable[Family]]


@pytest.fixture
def work(
    turns: Turns,
    tree: Tree,
    messages: Messages,
    events: Events,
    tasks: Tasks,
    published: list[Task],
    stored_runs: StoredRuns,
) -> Work:
    """Begin the first turn of a run, as the worker does that got its task."""

    async def begin(run_id: UUID) -> Family:
        await tasks.publish()
        root, *_ = [one for one in published if one.run_id == run_id]
        family = Family(
            root, turns, tree, messages, events, tasks, published, stored_runs
        )
        await family.begin(family.root)
        return family

    return begin


@pytest.fixture
async def family(request: pytest.FixtureRequest, start: Start, work: Work) -> Family:
    """A run whose root began. A test can name the type of the root."""
    return await work((await start(kind=getattr(request, "param", None))).run_id)


@pytest.fixture
def lists(database: Database, as_user: AsUser) -> Lists:
    return as_user(Lists(database))


class NoQueue:
    """Stands for NATS, which most tests of the API do without."""

    async def load(self) -> tuple[int, int] | None:
        return None


@pytest.fixture
def workers() -> Workers:
    return Workers()


@pytest.fixture
def system_of_api(
    database: Database, catalog: Catalog, workers: Workers, as_user: AsUser
) -> System:
    return as_user(System(database, catalog, workers, NoQueue()))


@pytest.fixture
async def entrance(
    database: Database, live: Live, tasks: Tasks, catalog: Catalog
) -> AsyncIterator[Entrance]:
    """The users, with the counts of the wrong tries of this test alone."""
    limits = SessionLimits(unused=timedelta(hours=8), whole=timedelta(hours=24))
    chats = ChatsLeftBehind(live, tasks, catalog)
    made = Entrance(database, limits, Seal(secrets.token_bytes(32)), chats)
    yield made
    # What is still added to the record needs the database.
    await asyncio.gather(*made.sessions._noting)


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    """How the server of a test knows its users."""
    return SignIn(entrance, "officina_session")


@pytest.fixture
async def api(
    stored_runs: StoredRuns,
    projects: Projects,
    credentials: Credentials,
    files: Files,
    folders_and_links: FoldersAndLinks,
    threads: Threads,
    chats: Chats,
    results: Results,
    lists: Lists,
    runs: Runs,
    messages: Messages,
    verdicts: Verdicts,
    wishes: Wishes,
    pauses: Pauses,
    live: Live,
    database: Database,
    tasks: Tasks,
    catalog: Catalog,
    system_of_api: System,
    sign_in: SignIn,
    public_address: str | None,
    packs: RepositoryPacks,
    signed_in: Any,
) -> AsyncIterator[AsyncClient]:
    app = create_app(
        stored_runs,
        projects,
        credentials,
        files,
        RemovedFiles(database, live),
        packs,
        WaitingFiles(database),
        folders_and_links,
        threads,
        chats,
        results,
        lists,
        runs,
        messages,
        verdicts,
        wishes,
        pauses,
        ConsoleByPerson(database, live, tasks, catalog),
        PointStories(database),
        MemoryWrittenOut(database),
        Histories(database),
        EveryFile(database),
        PointQuestions(database),
        MemoryByPerson(database, live, tasks, catalog),
        SkillLists(database, catalog),
        system_of_api,
        live,
        sign_in,
        public_address=public_address,
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://127.0.0.1",
        headers=signed_in.headers,
    ) as client:
        yield client


@pytest.fixture
def signed_in(
    request: pytest.FixtureRequest, database: Database, tables: str, let_in: Any
) -> Any:
    """Who asks through ``api``. It is nobody with the mark ``nobody_signed_in``."""
    return let_in(tables, nobody="nobody_signed_in" in request.keywords)


@pytest.fixture
def public_address() -> str | None:
    """The address behind a proxy. A test that needs one says so in its place."""
    return None


class Yard:
    """A project whose threads leave work, and the queue of its tasks."""

    def __init__(
        self,
        project_id: UUID,
        api: AsyncClient,
        threads: Threads,
        work: Work,
        events: Events,
        tasks: Tasks,
        closing: Closing,
        queues: tuple[list[CloseCopy], list[BringIn]],
        user: dict[str, str] | None,
    ) -> None:
        self.project_id = project_id
        self.api = api
        # Who asks through ``api``.
        self.user = user
        self._threads = threads
        self._work = work
        self._events = events
        self._tasks = tasks
        self._closing = closing
        self._to_close, self._to_bring_in = queues

    async def thread(self, title: str) -> UUID:
        return (await self._threads.open(self.project_id, title, None)).id

    async def run(
        self, thread: UUID, commit: str | None = None, *, closed: bool = True
    ) -> CloseCopy:
        """Let a run finish and leave a commit. Return the task to close its copy."""
        family = await self._work(await self._threads.enter(thread, "a", "engineer"))
        if commit is not None:
            await self._leave(family, commit)
        await family.finish(family.root)
        await self._tasks.publish()
        task = self._to_close[-1]
        if closed:
            await self.close_copy(task)
        return task

    async def close_copy(self, task: CloseCopy) -> None:
        owner = task.workplace.owner
        await self._closing.closed(
            given(CopyClosed, task=task.id, owner=owner, branch=None, kept=None)
        )

    async def close(self, thread: UUID, take: bool | None = True) -> Any:
        """Close a thread and return its result."""
        body = None if take is None else {"take_result": take}
        answer = await self.api.post(f"/api/threads/{thread}/close", json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()["result"]

    async def result(self, thread: UUID) -> Any:
        return (await self.api.get(f"/api/threads/{thread}")).json()["result"]

    async def state(self, thread: UUID) -> Any:
        return (await self.api.get(f"/api/threads/{thread}")).json()["state"]

    async def begin_last(self, thread: UUID) -> Family:
        """Begin the run at the end of the line of a thread."""
        *_, last = (await self.api.get(f"/api/threads/{thread}/runs")).json()
        return await self._work(UUID(last["id"]))

    async def end(
        self, family: Family, commit: str | None, outcome: Outcome | None, said: str
    ) -> None:
        """Let a run finish with a commit and with what the server acts on."""
        if commit is not None:
            await self._leave(family, commit)
        await family.finish(family.root, said, outcome)
        await self._tasks.publish()
        await self.close_copy(self._to_close[-1])

    async def _leave(self, family: Family, commit: str) -> None:
        data = BranchStoredData(
            branch=commit[:4], commit=commit, origin=None, thread=None
        )
        frame = family._frame(family.root)
        await self._events.take(BranchStored(**frame, data=data))

    async def handed_out(self) -> list[BringIn]:
        """Return the tasks to bring a result in that are new since the last look."""
        before = len(self._to_bring_in)
        await self._tasks.publish()
        return self._to_bring_in[before:]


@pytest.fixture
def yard_of(
    projects: Projects,
    api: AsyncClient,
    threads: Threads,
    work: Work,
    events: Events,
    tasks: Tasks,
    closing: Closing,
    to_close: list[CloseCopy],
    to_bring_in: list[BringIn],
    signed_in: Any,
) -> Callable[..., Awaitable[Yard]]:
    async def yard(**fields: Any) -> Yard:
        project = await projects.enter("parking", **fields)
        queues = (to_close, to_bring_in)
        return Yard(
            project.id,
            api,
            threads,
            work,
            events,
            tasks,
            closing,
            queues,
            signed_in.user,
        )

    return yard


@pytest.fixture
def memory_types() -> list[AgentType]:
    """Types that read as far in the memory as their names say."""

    def kind(name: str, memory: MemoryReach) -> AgentType:
        return AgentType(
            name=name,
            description="Works.",
            model="default",
            tools=() if memory == "none" else tuple(MEMORY_TOOLS),
            spawns=("all", "parent", "own", "none"),
            memory=memory,
            instructions="Work.",
        )

    return [
        kind("dispatcher", "all"),
        kind("coordinator", "all"),
        kind("all", "all"),
        kind("parent", "parent"),
        kind("own", "own"),
        kind("none", "none"),
    ]


class Marking:
    """The agents of one run and what they ask of the memory."""

    def __init__(self, memory: Memory, family: Any, database: Database) -> None:
        self._memory = memory
        self._database = database
        self.family = family
        self.root: UUID = family.root
        self._step = 10

    def point(self, **fields: Any) -> MarkPoint:
        """Return a request that marks a point."""
        known = {
            "point_kind": PointKind.FACT,
            "text": "The fee is rounded up.",
            "reason": "Two tests depend on it.",
            "evidence": (Evidence(sort="file", text="fees.py:12"),),
            "corrects": None,
        }
        return given(MarkPoint, **known | fields)

    async def ask(
        self,
        request: MemoryRequest,
        agent_id: UUID | None = None,
        turn: int | None = None,
    ) -> ConsoleAnswer:
        self._step += 2
        return await self._memory.ask(self.call(request, agent_id, turn))

    def call(
        self,
        request: MemoryRequest,
        agent_id: UUID | None = None,
        turn: int | None = None,
    ) -> AskMemory:
        return AskMemory(
            agent_id=agent_id or self.root,
            turn=turn or self.family.turn_of(agent_id or self.root),
            step=self._step,
            call_id="a",
            request=request,
        )

    async def mark(self, agent_id: UUID | None = None, **fields: Any) -> int:
        """Mark a point and return its number."""
        answer = await self.ask(self.point(**fields), agent_id)
        assert isinstance(answer, Done), answer
        return int(answer.text.split()[1])

    async def old_note(self, agent_id: UUID | None = None, text: str = "a") -> int:
        """Store a note at the level of an agent, as every agent once marked one."""
        async with self._database.transaction() as data:
            run = await data.runs.one(self.family.run_id)
            assert run is not None
            return await data.points.add(
                NewPoint(
                    level=PointLevel.AGENT,
                    project_id=run.project_id,
                    thread_id=run.thread_id,
                    agent_id=agent_id or self.root,
                    turn=1,
                    kind=PointKind.NOTE,
                    text=text,
                    found_by=agent_id or self.root,
                )
            )

    async def told(self, request: MemoryRequest, agent_id: UUID | None = None) -> str:
        answer = await self.ask(request, agent_id)
        assert isinstance(answer, Done), answer
        return answer.text

    async def refused(
        self, request: MemoryRequest, agent_id: UUID | None = None
    ) -> str:
        answer = await self.ask(request, agent_id)
        assert isinstance(answer, NotAllowed), answer
        return answer.reason

    async def spawn(self, kind: str, by: UUID | None = None) -> UUID:
        """Spawn an agent and begin its turn."""
        before = {one.id for one in await self.family.agents()}
        call_id = f"{kind}-{len(before)}"
        await self.family.spawn(call_id, kind, by)
        (new,) = {one.id for one in await self.family.agents()} - before
        await self.family.begin(new)
        return UUID(str(new))


@pytest.fixture
def by_person(
    database: Database,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
    as_user: AsUser,
) -> MemoryByPerson:
    return as_user(MemoryByPerson(database, live, tasks, catalog))


@pytest.fixture
def marking_of(memory: Memory, database: Database) -> Callable[[Any], Marking]:
    return lambda family: Marking(memory, family, database)


@pytest.fixture
async def marking(
    memory: Memory, threads: Threads, console: UUID, work: Any, database: Database
) -> Marking:
    """A run in a thread of a project."""
    project_id = (await threads.one(console)).project_id
    thread = await threads.open(project_id, "Fees", None)
    return Marking(
        memory, await work(await threads.enter(thread.id, "a task")), database
    )


@pytest.fixture
def console_types(memory_types: list[AgentType]) -> Catalog:
    """The coordinator has the tools of a console too."""
    types = [
        one.model_copy(update={"tools": (*one.tools, *CONSOLE_TOOLS)})
        if one.name == "coordinator"
        else one
        for one in memory_types
    ]
    return Catalog(types)


class Memories:
    """A project whose threads leave points and whose console decides on them."""

    def __init__(
        self,
        database: Database,
        threads: Threads,
        work: Any,
        marking_of: Callable[[Any], Any],
        console: UUID,
        project_id: UUID,
    ) -> None:
        self.database = database
        self._threads = threads
        self.work = work
        self.marking_of = marking_of
        self.console = console
        self.project_id = project_id

    async def thread(self, title: str = "Fees") -> UUID:
        return UUID(str((await self._threads.open(self.project_id, title, None)).id))

    async def begin(self, thread_id: UUID, *, go_on: bool = False) -> Any:
        run_id = await self._threads.enter(thread_id, "a", go_on=go_on)
        return self.marking_of(await self.work(run_id))

    async def leave(
        self, thread_id: UUID, *texts: str, go_on: bool = False
    ) -> list[int]:
        """Let a run mark points and end. Return the numbers of the offers."""
        before = {one.id for one in await self.entries()}
        run = await self.begin(thread_id, go_on=go_on)
        for text in texts:
            await run.mark(text=text)
        await run.family.finish(run.root)
        return [one.id for one in await self.entries() if one.id not in before]

    async def coordinate(self) -> tuple[Any, str]:
        """Begin the run of the console that is next. Return it and what it is told."""
        run, console = await self.brief()
        return run, console.points or ""

    async def brief(self, *, go_on: bool = False) -> tuple[Any, ConsoleBriefing]:
        """Begin the run of the console that is next. Return it and what it gets.

        Its first turn is lost, and the second one is told the same.
        """
        line = await self._threads.runs(self.console)
        waits = [one.id for one in line if one.state == "opened"]
        run_id = (
            waits[0]
            if waits
            else await self._threads.enter(self.console, "b", go_on=go_on)
        )
        family = await self.work(run_id)
        briefing = await family.begin(family.root)
        assert isinstance(briefing, Briefing)
        assert briefing.console is not None
        return self.marking_of(family), briefing.console

    async def entries(self) -> list[Point]:
        async with self.database.transaction() as data:
            return await data.points.of_project(self.project_id)

    async def entry(self, number: int) -> tuple[Point, list[Change]]:
        async with self.database.transaction() as data:
            point = await data.points.one(number)
            assert point is not None
            return point, await data.points.changes_of(number)

    async def of_thread(self, thread_id: UUID) -> list[Point]:
        async with self.database.transaction() as data:
            return await data.points.of_thread(thread_id)

    async def states(self, thread_id: UUID) -> set[PointState]:
        return {one.state for one in await self.of_thread(thread_id)}


@pytest.fixture
async def project(
    database: Database,
    projects: Projects,
    threads: Threads,
    work: Any,
    marking_of: Callable[[Any], Any],
    console: UUID,
) -> Memories:
    project_id = (await threads.one(console)).project_id
    return Memories(database, threads, work, marking_of, console, project_id)


@pytest.fixture
def writer() -> AgentType:
    """The type of the writer. It names more than such an agent gets."""
    return AgentType(
        name=DIRECTORY_TYPE,
        description="Writes.",
        model="small",
        tools=("search_web", "read_point"),
        spawns=(),
        workplace="own",
        memory="all",
        instructions="Sort.",
    )


@pytest.fixture
def types_with_a_writer(
    console_types: Catalog, memory_types: Any, writer: AgentType
) -> Catalog:
    names = [one.name for one in memory_types]
    types = [console_types.type(name) for name in names]
    return Catalog([*(one for one in types if one is not None), writer])


class Upkeep:
    """A project whose directory holds two lines."""

    def __init__(self, project: Any, by_person: MemoryByPerson, runs: Runs) -> None:
        self.project = project
        self.by_person = by_person
        self._runs = runs

    async def write(self, *texts: str, **more: Any) -> list[int]:
        """Let a person write entries."""
        return [
            await self.by_person.write(
                self.project.project_id,
                NewEntry(kind=PointKind.CONVENTION, text=one, **more),
            )
            for one in texts
        ]

    async def fill(self) -> list[int]:
        """Write one entry more than fits."""
        return await self.write(*["a" * 40] * 3)

    async def thread(self) -> Thread | None:
        async with self.project.database.transaction() as data:
            threads = await data.threads.of_project(self.project.project_id)
        return next((one for one in threads if one.kind == ThreadKind.UPKEEP), None)

    async def runs(self) -> list[Run]:
        thread = await self.thread()
        if thread is None:
            return []
        async with self.project.database.transaction() as data:
            return list(await data.runs.of_thread(thread.id))

    async def states(self) -> list[RunState]:
        return [one.state for one in await self.runs()]

    async def begin(self) -> Any:
        """Begin the newest run."""
        return await self.project.work((await self.runs())[-1].id)

    async def end(self, *, failed: bool = False) -> None:
        family = await self.begin()
        await (family.fail if failed else family.finish)(family.root)

    async def stop(self) -> None:
        await self._runs.stop((await self.runs())[-1].id)


@pytest.fixture
async def upkeep(
    project: Any, by_person: MemoryByPerson, projects: Projects, runs: Runs
) -> Upkeep:
    # One line of the entries below has 62 characters with its end, so two of them fit.
    await projects.change(project.project_id, directory_size=130)
    return Upkeep(project, by_person, runs)


class Coordinator:
    """The agent in the console of a project, moved by hand."""

    def __init__(
        self,
        console: Console,
        messages: Messages,
        threads: Threads,
        projects: Projects,
        project: Any,
    ) -> None:
        self._console = console
        self._messages = messages
        self._threads = threads
        self._projects = projects
        self._project = project
        self._step = 20
        self.family: Any = None

    async def begin(self, task: str = "Look around.") -> None:
        """Begin a run that a person entered with a text."""
        run_id = await self._threads.enter(self._project.console, task)
        self.family = await self._project.work(run_id)

    async def begin_by_notice(self) -> None:
        """Begin the run that the server entered, since a thread came to rest."""
        run, _ = await self._project.brief()
        self.family = run.family

    @property
    def id(self) -> UUID:
        return UUID(str(self.family.root))

    def call(self, request: ConsoleRequest) -> AskConsole:
        self._step += 2
        return AskConsole(
            agent_id=self.id,
            turn=self.family.turn_of(self.id),
            step=self._step,
            call_id="a",
            request=request,
        )

    async def send(self, call: AskConsole) -> str:
        answer = await self._console.ask(call)
        assert isinstance(answer, Done | NotAllowed)
        return answer.text if isinstance(answer, Done) else answer.reason

    async def add(
        self, address: str = "https://docs.example/parking", name: str = "docs"
    ) -> str:
        """Add a link."""
        return await self.send(self.call(AddLink(name=name, address=address)))

    async def remove(self, name: str = "docs") -> str:
        """Remove a link."""
        return await self.send(self.call(RemoveLink(name=name)))

    async def gets(self, text: str) -> None:
        """Let a person write to the coordinator, which takes the text."""
        await self._messages.write(self.id, text)
        async with self._project.database.transaction() as data:
            waits = await data.person_messages.waiting(self.id)
            await data.person_messages.end(self.id, [one.id for one in waits], "taken")

    async def asks(self, question: str, answer: str) -> None:
        """Let the coordinator ask a person, who answers. Its next turn begins."""
        await self.family.ask(self.id, question)
        await self.family.wait("ask")
        await self._messages.send_as_person(Answer(to=self.id, text=answer))
        await self.family.begin(self.id)

    async def links(self) -> list[LinkFields]:
        return list((await self._projects.one(self._project.project_id)).links)

    async def has(self, *links: LinkFields, folders: tuple[str, ...] = ()) -> None:
        """Store links and folders of the project, in place of those before."""
        fields = {"links": list(links), "folders": list(folders)}
        async with self._project.database.transaction() as data:
            await data.projects.change(self._project.project_id, fields)


@pytest.fixture
def coordinator(
    console_requests: Console,
    messages: Messages,
    threads: Threads,
    projects: Projects,
    project: Any,
) -> Coordinator:
    return Coordinator(console_requests, messages, threads, projects, project)
