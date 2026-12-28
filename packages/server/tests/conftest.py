"""The database and the connections that the tests of the server share."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from nats.aio.client import Client
from nats.js.errors import NotFoundError

from agent_xt_client.connection import WorkerConnection
from agent_xt_client.connection import connect as connect_worker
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
from agent_xt_common.texts import cut_text
from agent_xt_server.data.connection import connect
from agent_xt_server.data.database import Database
from agent_xt_server.data.revisions import upgrade
from agent_xt_server.data.stream import create_stream, stream_name
from agent_xt_server.domain.runs import Runs

MakeEvent = Callable[..., Event]


@pytest.fixture(scope="session")
def tables(postgres_url: str) -> str:
    """The address of the shared database with its tables."""
    upgrade(postgres_url)
    return postgres_url


@pytest.fixture
async def database(tables: str) -> AsyncIterator[Database]:
    """The shared database without any run."""
    with psycopg.connect(tables) as connection:
        connection.execute("TRUNCATE runs, events")
    database = Database(tables)
    yield database
    await database.close()


@pytest.fixture
def runs(database: Database) -> Runs:
    return Runs(database)


@pytest.fixture
async def nats_client(
    nats_address: str, nats_server: tuple[str, str], subject_prefix: str
) -> AsyncIterator[Client]:
    """The connection of the server. The stream of the test goes at the end."""
    async with connect(nats_address, *nats_server) as client:
        yield client
        with suppress(NotFoundError):
            await client.jetstream().delete_stream(stream_name(subject_prefix))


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
def make_event() -> MakeEvent:
    """Build an event of a kind for a run, one agent for each test."""
    agent_id = uuid4()

    def make(run_id: UUID, seq: int, kind: str = "model_requested") -> Event:
        frame: dict[str, Any] = {
            "id": uuid4(),
            "run_id": run_id,
            "agent_id": agent_id,
            "turn": 1,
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
