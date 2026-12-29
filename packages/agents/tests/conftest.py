"""The connections of the tests. No test of the agents reaches a model."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from uuid import uuid4

import nats
import pytest
from nats.aio.client import Client
from pydantic_ai.models import override_allow_model_requests

from agent_xt_agents.connection import WorkerConnection, connect
from agent_xt_common.events import Event, ModelRequested, ModelRequestedData
from agent_xt_common.subjects import all_events


@pytest.fixture(autouse=True)
def no_model_requests() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


@pytest.fixture
async def worker(
    nats_address: str, nats_worker: tuple[str, str], subject_prefix: str
) -> AsyncIterator[WorkerConnection]:
    """The connection under test, with a short wait."""
    async with connect(
        nats_address, *nats_worker, subject_prefix, timeout=1
    ) as connection:
        yield connection


@pytest.fixture
async def server(
    nats_address: str, nats_server: tuple[str, str]
) -> AsyncIterator[Client]:
    """A bare connection as the user ``server``."""
    user, password = nats_server
    client = await nats.connect(
        nats_address, user=user, password=password, inbox_prefix="_INBOX_SERVER"
    )
    yield client
    await client.close()


@pytest.fixture
async def stream(server: Client, subject_prefix: str) -> AsyncIterator[str]:
    """The name of a stream that stores the events of the test."""
    name = f"EVENTS_{subject_prefix}"
    await server.jetstream().add_stream(
        name=name, subjects=[all_events(subject_prefix)]
    )
    yield name
    await server.jetstream().delete_stream(name)


@pytest.fixture
def event() -> Event:
    return ModelRequested(
        id=uuid4(),
        run_id=uuid4(),
        agent_id=uuid4(),
        turn=1,
        seq=1,
        time=datetime.now(UTC),
        data=ModelRequestedData(request=1),
    )
