"""The database and the connections that the tests of the server share."""

from __future__ import annotations

import asyncio
import inspect
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from itertools import count
from types import SimpleNamespace
from typing import Any, Protocol, TypeVar
from uuid import UUID, uuid4

import nats
import psycopg
import pytest
import uvicorn
from fastapi import FastAPI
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
from benethos_officina_common.messaging.event_data import (
    AgentFailedData,
    AgentFinishedData,
    AgentStartedData,
    ModelRequestedData,
)
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentStarted,
    Event,
    ModelRequested,
)
from benethos_officina_common.messaging.subjects import tasks_stream
from benethos_officina_common.messaging.turns import (
    AnyTask,
    BeginTurn,
    BringIn,
    CloseCopy,
    PackRepository,
    RemoveReadingCopy,
    Task,
)
from benethos_officina_common.states import RunState
from benethos_officina_common.texts import cut_text
from benethos_officina_common.users import Access, Role
from benethos_officina_server.data.messaging.connection import connect
from benethos_officina_server.data.messaging.stream import create_stream, stream_name
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.data.storage.tables.all_tables import metadata
from benethos_officina_server.domain import times
from benethos_officina_server.domain.catalog import DIRECTORY_TYPE, Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.leaving import LeftBehind
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.own import PointLimits
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.places import Places
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.credentials import Credentials, Seal
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.files_in_archive import EveryFile
from benethos_officina_server.domain.projects.histories import Histories
from benethos_officina_server.domain.projects.links import Links
from benethos_officina_server.domain.projects.listing import Lists
from benethos_officina_server.domain.projects.members import ProjectMembers
from benethos_officina_server.domain.projects.owners import Owners
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.skills import SkillLists
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import StoredRuns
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
from benethos_officina_server.domain.users import passwords
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.sessions import SessionLimits
from benethos_officina_server.domain.workers import Workers
from benethos_officina_server.shared import places
from benethos_officina_server.web.app import create_app
from benethos_officina_server.web.parts import PartsOfWeb
from benethos_officina_server.web.who_asks import SignIn
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.connection.opening import connect as connect_worker
from given_console import Coordinator
from given_memory import Marking, Memories, Upkeep
from given_messages import given
from given_projects import Filling
from given_runs import Family, Work, Yard
from given_times import Clock

Part = TypeVar("Part")

MakeEvent = Callable[..., Event]
BeginRun = Callable[..., Awaitable[UUID]]
Start = Callable[..., Awaitable[Task]]
Working = Callable[..., Awaitable[UUID]]
UntilWaiting = Callable[[int], Awaitable[None]]
GiveAccess = Callable[[UUID, UUID, Access], Awaitable[None]]


class AsUser(Protocol):
    """Let a part of the server act for the user of a test."""

    def __call__(self, part: Part) -> Part: ...


@pytest.fixture(autouse=True)
def cheap_hashes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hash a password with the least work that Argon2 allows.

    Most tests only need somebody who is signed in. ``test_users.py`` keeps the real
    numbers. They stand in the code alone, so nothing but a test can change them.
    """
    monkeypatch.setattr(passwords, "_MEMORY", 8)
    monkeypatch.setattr(passwords, "_PASSES", 1)


@pytest.fixture(autouse=True)
def side_of_the_switch(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Let projects be private, or open to everybody, for a test that names a side."""
    mark = request.node.get_closest_marker("projects")
    if mark is not None:
        (side,) = mark.args
        monkeypatch.setattr(places, "_PRIVATE", side == "private")


@pytest.fixture(scope="session")
def tables(postgres_url: str) -> str:
    """The address of the shared database with its tables."""
    upgrade(postgres_url)
    return postgres_url


@pytest.fixture
async def database(tables: str) -> AsyncIterator[Database]:
    """The shared database without any run."""
    with psycopg.connect(tables) as connection:
        connection.execute(f"TRUNCATE {', '.join(metadata.tables)}")
    database = Database(tables)
    yield database
    await database.close()


@pytest.fixture
def until_waiting(tables: str) -> UntilWaiting:
    """Wait until so many connections of the database wait for a lock."""
    query = (
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )

    async def wait(wanted: int) -> None:
        with psycopg.connect(tables, autocommit=True) as connection:
            while connection.execute(query).fetchone() != (wanted,):
                await asyncio.sleep(0.02)

    return wait


@pytest.fixture
def written(tables: str) -> Callable[..., None]:
    """Set when a text of a chat was written, the first one without a place."""

    def at(chat: UUID, time: datetime, place: int = 1) -> None:
        with psycopg.connect(tables) as connection:
            connection.execute(
                "UPDATE runs SET opened_at = %s WHERE thread_id = %s AND place = %s",
                (time, chat, place),
            )

    return at


@pytest.fixture
def in_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    """Write every time as the one in UTC, wherever a test runs."""
    monkeypatch.setattr(times, "of_this_machine", lambda at: at.astimezone(UTC))


@pytest.fixture
def one_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let every time of this machine be the same one."""
    at = datetime(2001, 2, 3, 4, 5, 6, tzinfo=UTC)
    monkeypatch.setattr(times, "of_this_machine", lambda _: at)


@pytest.fixture
def user_id(signed_in: Any) -> UUID:
    """The user who acts in a test, also in one where nobody is signed in."""
    return signed_in.user_id or uuid4()


@pytest.fixture
def stored_user_id(signed_in: Any, tables: str, let_in: Any) -> UUID:
    """A user that the database knows, also in a test where nobody is signed in."""
    found: UUID = signed_in.user_id or let_in(tables).user_id
    return found


@pytest.fixture
def another_user_id(tables: str, let_in: Any) -> UUID:
    """A user beside the one of the test, who is no administrator."""
    found: UUID = let_in(tables, name="Bo", role=Role.USER).user_id
    return found


@pytest.fixture
def as_user(user_id: UUID) -> AsUser:
    """Name the user of the test in each call that says who acts and names no one."""

    def act(part: Part) -> Part:
        for name, method in inspect.getmembers(part, inspect.ismethod):
            by = inspect.signature(method).parameters.get("by")
            if by is not None and not name.startswith("_"):
                setattr(part, name, partial(method, by=user_id))
        return part

    return act


@pytest.fixture
def give_access(database: Database) -> GiveAccess:
    """Let a user into a project of another one, straight at the storage."""

    async def give(project_id: UUID, user_id: UUID, access: Access) -> None:
        async with database.transaction() as data:
            await data.project_members.give(project_id, user_id, access)

    return give


@pytest.fixture
def stored_runs(database: Database, as_user: AsUser) -> StoredRuns:
    return as_user(StoredRuns(database))


@pytest.fixture
def live(stored_runs: StoredRuns, as_user: AsUser) -> Live:
    return as_user(Live(stored_runs))


@pytest.fixture
def sign_clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """The clock of what is shown. A sign counts the seconds since it came."""
    clock = Clock()
    # Only the signs read it. The loop of asyncio keeps the real clock.
    monkeypatch.setattr(
        "benethos_officina_server.domain.runs.live.time",
        SimpleNamespace(monotonic=clock),
    )
    return clock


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
def agent_files(database: Database, live: Live) -> AgentFiles:
    return AgentFiles(database, live)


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
def links(database: Database, live: Live, as_user: AsUser) -> Links:
    return as_user(Links(database, live))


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
def with_repository(
    projects: Projects, threads: Threads, database: Database
) -> Callable[..., Awaitable[Project]]:
    """Enter a project in whose repository a run has started.

    Only then something of it can be packed. The repository is empty, or with
    ``remote`` a clone of that.
    """

    async def enter(
        name: str, remote: str | None = None, start_branch: str | None = None
    ) -> Project:
        project = await projects.enter(
            name,
            makes_repository=remote is None,
            remote=remote,
            start_branch=start_branch,
        )
        thread = await threads.open(project.id, "Begin", None)
        run_id = await threads.enter(thread.id, "Begin.")
        async with database.transaction() as data:
            await data.runs.set_start(run_id, "main", "0a" * 20, None)
        return project

    return enter


@pytest.fixture
async def console(projects: Projects, threads: Threads) -> UUID:
    """The console of a project that has no other thread."""
    project = await projects.enter("yard", makes_repository=True)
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
        project = await projects.enter(name, makes_repository=True)
        thread = await threads.open(project.id, "The only one", None)
        return await threads.enter(thread.id, task, kind)

    return begin


@pytest.fixture
def states(threads: Threads) -> Callable[[UUID], Awaitable[list[RunState]]]:
    """Return the states of the runs of a thread, by their place."""

    async def states(thread_id: UUID) -> list[RunState]:
        return [one.state for one in await threads.runs(thread_id)]

    return states


@pytest.fixture
async def line(projects: Projects, threads: Threads, stored_user_id: UUID) -> str:
    """The address at which runs are entered in the line of one thread."""
    project = await projects.enter("line", by=stored_user_id, makes_repository=True)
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
def _database_first(request: pytest.FixtureRequest) -> None:
    """Open the database of a test before NATS, so that it closes after it.

    An answer that still goes on gives its connection back before the end then.
    """
    if "database" in request.fixturenames:
        request.getfixturevalue("database")


@pytest.fixture
async def nats_client(
    _database_first: None,
    nats_address: str,
    nats_server: tuple[str, str],
    subject_prefix: str,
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
async def worker_client(
    nats_address: str, nats_worker: tuple[str, str]
) -> AsyncIterator[Client]:
    """A bare connection as the user ``worker``."""
    user, password = nats_worker
    client = await nats.connect(nats_address, user=user, password=password)
    yield client
    await client.close()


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
    left = LeftBehind(live, tasks, catalog)
    made = Entrance(database, limits, Seal(secrets.token_bytes(32)), left)
    yield made
    # What is still added to the record needs the database.
    await asyncio.gather(*made.sessions._noting)


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    """How the server of a test knows its users."""
    return SignIn(entrance, "officina_session")


@pytest.fixture
def app(
    stored_runs: StoredRuns,
    projects: Projects,
    credentials: Credentials,
    files: Files,
    links: Links,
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
) -> FastAPI:
    """The server of a test, without NATS."""
    return create_app(
        PartsOfWeb(
            places=Places(database),
            reader=stored_runs,
            projects=projects,
            owners=Owners(database, live),
            project_members=ProjectMembers(database, live),
            credentials=credentials,
            files=files,
            removed_files=RemovedFiles(database, live),
            packs=packs,
            waiting_files=WaitingFiles(database),
            links=links,
            threads=threads,
            chats=chats,
            chat_members=ChatMembers(database, live),
            results=results,
            lists=lists,
            runs=runs,
            messages=messages,
            verdicts=verdicts,
            wishes=wishes,
            pauses=pauses,
            console=ConsoleByPerson(database, live, tasks, catalog),
            points=PointStories(database),
            written_memory=MemoryWrittenOut(database),
            histories=Histories(database),
            every_file=EveryFile(database),
            point_questions=PointQuestions(database),
            memory=MemoryByPerson(database, live, tasks, catalog),
            skills=SkillLists(database, catalog),
            system=system_of_api,
            live=live,
            sign_in=sign_in,
        ),
        public_address=public_address,
    )


@pytest.fixture
async def api(app: FastAPI, signed_in: Any) -> AsyncIterator[AsyncClient]:
    """The page of the user of a test, which asks the server."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://127.0.0.1",
        headers=signed_in.headers,
    ) as client:
        yield client


@dataclass(frozen=True)
class Somebody:
    """A user beside the one of the test, and the page that asks for them."""

    id: UUID
    api: AsyncClient
    # What the browser sends with a live connection.
    headers: dict[str, str]


LetSomebodyIn = Callable[..., Awaitable[Somebody]]


@pytest.fixture
async def somebody(
    app: FastAPI, tables: str, let_in: Any
) -> AsyncIterator[LetSomebodyIn]:
    """Let further users in. Each has a page of the same server."""
    async with AsyncExitStack() as pages:

        async def enter(name: str, role: Role = Role.USER) -> Somebody:
            signed = let_in(tables, name=name, role=role)
            page = AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://127.0.0.1",
                headers=signed.headers,
            )
            await pages.enter_async_context(page)
            return Somebody(signed.user_id, page, signed.headers)

        yield enter


@pytest.fixture
async def address(app: FastAPI) -> AsyncIterator[str]:
    """The address of the server at a real port, for the live connections."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None)
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    async with asyncio.timeout(5):
        while not server.started:
            await asyncio.sleep(0.01)
    yield f"ws://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    await serving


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
    user_id: UUID,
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
            user_id,
        )

    return yard


@pytest.fixture
def filling(
    database: Database,
    projects: Projects,
    threads: Threads,
    work: Work,
    verdicts: Verdicts,
    user_id: UUID,
) -> Filling:
    """Enters projects of the user of a test, and lets something wait in them."""
    return Filling(database, projects, threads, work, verdicts, user_id)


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
def marking_of(memory: Memory, database: Database) -> Callable[[Family], Marking]:
    return lambda family: Marking(memory, family, database)


@pytest.fixture
async def marking(
    memory: Memory, threads: Threads, console: UUID, work: Work, database: Database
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


@pytest.fixture
async def project(
    database: Database,
    projects: Projects,
    threads: Threads,
    work: Work,
    marking_of: Callable[[Family], Marking],
    console: UUID,
    user_id: UUID,
) -> Memories:
    project_id = (await threads.one(console)).project_id
    return Memories(database, threads, work, marking_of, console, project_id, user_id)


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


@pytest.fixture
async def upkeep(
    project: Memories,
    by_person: MemoryByPerson,
    projects: Projects,
    runs: Runs,
    user_id: UUID,
) -> Upkeep:
    # One line of the entries below has 62 characters with its end, so two of them fit.
    await projects.change(project.project_id, directory_size=130)
    return Upkeep(project, by_person, runs, user_id)


@pytest.fixture
def coordinator(
    console_requests: Console,
    messages: Messages,
    threads: Threads,
    projects: Projects,
    project: Memories,
    user_id: UUID,
) -> Coordinator:
    return Coordinator(console_requests, messages, threads, projects, project, user_id)
