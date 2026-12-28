"""A worker connects and opens a run, or gets one plain sentence."""

from __future__ import annotations

import logging
import socket
from uuid import uuid4

import pytest
from nats.aio.client import Client
from nats.aio.msg import Msg

from agent_xt_client.connection import (
    RunRefusedError,
    ServerConnectionError,
    WorkerConnection,
    connect,
)
from agent_xt_common.requests import (
    OpenRunAnswer,
    RunOpened,
    RunRefused,
    answer_to_bytes,
    request_from_bytes,
)
from agent_xt_common.subjects import SubjectError, open_run


async def _answer_with(
    server: Client, prefix: str, answer: OpenRunAnswer | bytes | None
) -> list[str]:
    """Answer each request to open a run. Return the tasks that arrive."""
    tasks: list[str] = []

    async def respond(message: Msg) -> None:
        tasks.append(request_from_bytes(message.data).task)
        if answer is not None:
            data = answer if isinstance(answer, bytes) else answer_to_bytes(answer)
            await message.respond(data)

    await server.subscribe(open_run(prefix), cb=respond)
    await server.flush()
    return tasks


async def test_the_id_of_the_opened_run_comes_back(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    run_id = uuid4()
    tasks = await _answer_with(server, subject_prefix, RunOpened(run_id=run_id))
    assert await worker.open_run("Read a file.") == run_id
    assert tasks == ["Read a file."]


async def test_a_refusal_gives_its_reason(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    await _answer_with(server, subject_prefix, RunRefused(reason="No more runs."))
    with pytest.raises(RunRefusedError, match="opened no run: No more runs."):
        await worker.open_run("Read a file.")


async def test_a_server_that_stays_silent_ends_in_an_error(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    await _answer_with(server, subject_prefix, None)
    with pytest.raises(ServerConnectionError, match="did not answer in time"):
        await worker.open_run("Read a file.")


async def test_no_server_at_all_ends_in_an_error(worker: WorkerConnection) -> None:
    with pytest.raises(ServerConnectionError, match="No server answers"):
        await worker.open_run("Read a file.")


async def test_a_broken_answer_ends_in_an_error(
    worker: WorkerConnection, server: Client, subject_prefix: str
) -> None:
    await _answer_with(server, subject_prefix, b"{}")
    with pytest.raises(ServerConnectionError, match="is not valid"):
        await worker.open_run("Read a file.")


async def test_a_wrong_password_ends_in_an_error_that_does_not_name_it(
    nats_address: str,
    nats_worker: tuple[str, str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    wrong = uuid4().hex
    with pytest.raises(ServerConnectionError, match="refused the user") as failure:
        async with connect(nats_address, nats_worker[0], wrong, timeout=0.5):
            pass
    assert wrong not in str(failure.value)
    assert wrong not in caplog.text


async def test_an_address_without_a_server_ends_in_an_error() -> None:
    with socket.socket() as taken:
        # Bound and not listening, so nothing answers here.
        taken.bind(("127.0.0.1", 0))
        address = f"nats://127.0.0.1:{taken.getsockname()[1]}"
        with pytest.raises(ServerConnectionError, match="did not answer in time"):
            async with connect(address, "worker", "", timeout=0.5):
                pass


async def test_a_prefix_that_is_no_token_is_refused(nats_address: str) -> None:
    with pytest.raises(SubjectError):
        async with connect(nats_address, "worker", "", "a.b"):
            pass
