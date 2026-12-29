"""The database and the connections that the tests of the server share."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from nats.aio.client import Client
from nats.js.errors import NotFoundError

from agent_xt_agents.connection import WorkerConnection
from agent_xt_agents.connection import connect as connect_worker
from agent_xt_common.agent_types import AgentType
from agent_xt_common.events import (
    AgentFailed,
    AgentFailedData,
    AgentFinished,
    AgentFinishedData,
    AgentStarted,
    AgentStartedData,
    Event,
    ModelRequested,
    ModelRequestedData,
)
from agent_xt_common.subjects import tasks_stream
from agent_xt_common.texts import cut_text
from agent_xt_common.turns import BeginTurn, Task
from agent_xt_common.workflows import Workflow
from agent_xt_server.data.connection import connect
from agent_xt_server.data.database import Database
from agent_xt_server.data.revisions import upgrade
from agent_xt_server.data.stream import create_stream, stream_name
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.events import Events
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.questions import Questions
from agent_xt_server.domain.reading import StoredRuns
from agent_xt_server.domain.runs import Runs
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.tree import Limits, Tree
from agent_xt_server.domain.turns import Turns

MakeEvent = Callable[..., Event]
Start = Callable[..., Awaitable[Task]]
Working = Callable[..., Awaitable[UUID]]


@pytest.fixture(scope="session")
def tables(postgres_url: str) -> str:
    """The address of the shared database with its tables."""
    upgrade(postgres_url)
    return postgres_url


@pytest.fixture
async def database(tables: str) -> AsyncIterator[Database]:
    """The shared database without any run."""
    with psycopg.connect(tables) as connection:
        connection.execute("TRUNCATE runs, agents, steps, tasks, calls, events")
    database = Database(tables)
    yield database
    await database.close()


@pytest.fixture
def stored_runs(database: Database) -> StoredRuns:
    return StoredRuns(database)


@pytest.fixture
def live(stored_runs: StoredRuns) -> Live:
    return Live(stored_runs)


@pytest.fixture
def published() -> list[Task]:
    """The tasks that reached the queue."""
    return []


@pytest.fixture
def tasks(database: Database, published: list[Task]) -> Tasks:
    class Queue:
        async def publish(self, task: Task) -> None:
            published.append(task)

    return Tasks(database, Queue())


@pytest.fixture
def catalog() -> Catalog:
    """The type of the root of a run, others that it may spawn, and a workflow."""

    def kind(name: str, *spawns: str) -> AgentType:
        return AgentType(
            name=name,
            description=f"Works as {name}.",
            model="default",
            tools=("read_file",),
            spawns=spawns,
            adviser=None,
            instructions="Read what the task needs.",
        )

    return Catalog(
        [
            kind("dispatcher", "helper", "reader"),
            kind("reader", "helper", "reader"),
            kind("helper"),
        ],
        [
            Workflow(
                name="read-twice",
                description="For hard questions.",
                lead="reader",
                instructions="Read everything twice.",
            )
        ],
    )


@pytest.fixture
def runs(database: Database, live: Live, tasks: Tasks, catalog: Catalog) -> Runs:
    return Runs(database, live, tasks, catalog)


@pytest.fixture
def turns(database: Database, live: Live, tasks: Tasks, catalog: Catalog) -> Turns:
    return Turns(database, live, tasks, catalog, confirm_within=30)


@pytest.fixture
def tree(database: Database, live: Live, tasks: Tasks, catalog: Catalog) -> Tree:
    return Tree(database, live, tasks, catalog, Limits(agents=5, depth=3))


@pytest.fixture
def questions(database: Database, live: Live, tasks: Tasks) -> Questions:
    return Questions(database, live, tasks)


@pytest.fixture
def events(database: Database, live: Live, tasks: Tasks) -> Events:
    return Events(database, live, tasks)


@pytest.fixture
def start(runs: Runs, tasks: Tasks, published: list[Task]) -> Start:
    """Start a run and return its first task."""

    async def start(task: str = "a task") -> Task:
        run_id = await runs.start(task)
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
    return await create_stream(
        nats_client, subject_prefix, max_age=600, max_bytes=1024 * 1024
    )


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
                started = AgentStartedData(
                    agent="reader", model="small", task=cut_text("a task")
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
        return ModelRequested(**frame, data=ModelRequestedData(request=seq))

    return make
