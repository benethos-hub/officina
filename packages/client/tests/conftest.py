"""The connections that the tests of the client share."""

from __future__ import annotations

from collections.abc import AsyncIterator

import nats
import pytest
from nats.aio.client import Client

from agent_xt_client.connection import WorkerConnection, connect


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
