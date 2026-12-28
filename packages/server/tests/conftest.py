"""The database that the tests of the server share."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest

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
from agent_xt_server.storage.database import Database
from agent_xt_server.storage.revisions import upgrade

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
def make_event() -> MakeEvent:
    """Build an event of a kind for a run, one agent for each test."""
    agent_id = uuid4()

    def make(run_id: UUID, seq: int, kind: str = "model_requested") -> Event:
        frame: dict[str, Any] = {
            "id": uuid4(),
            "run_id": run_id,
            "agent_id": agent_id,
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
