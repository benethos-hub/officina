"""The server makes its stream and answers the requests of the workers."""

from __future__ import annotations

from uuid import UUID, uuid4

import nats
import pytest
from nats.aio.client import Client

from agent_xt_client.connection import RunRefusedError, WorkerConnection
from agent_xt_common.requests import (
    OpenRun,
    RunRefused,
    answer_from_bytes,
    request_to_bytes,
)
from agent_xt_common.subjects import open_run as open_run_subject
from agent_xt_server.messaging.connection import MessagingError, connect
from agent_xt_server.messaging.requests import answer_requests
from agent_xt_server.messaging.stream import create_stream, stream_name
from agent_xt_server.storage.database import Database


def test_the_stream_is_named_after_a_prefix_of_its_own() -> None:
    assert stream_name("axt") == "EVENTS"
    assert stream_name("t1") == "EVENTS_t1"


async def test_a_second_start_leaves_the_stream_as_it_is(
    nats_client: Client, stream: str, subject_prefix: str
) -> None:
    before = (await nats_client.jetstream().stream_info(stream)).config
    assert before.subjects == [f"{subject_prefix}.events.>"]
    assert (before.max_age, before.max_bytes) == (600, 1024 * 1024)
    assert before.duplicate_window == 120

    assert (
        await create_stream(nats_client, subject_prefix, max_age=900, max_bytes=2**21)
        == stream
    )
    assert (await nats_client.jetstream().stream_info(stream)).config == before


async def test_a_worker_opens_a_run_in_the_database(
    nats_client: Client,
    worker: WorkerConnection,
    database: Database,
    subject_prefix: str,
) -> None:
    await answer_requests(nats_client, subject_prefix, database.open_run)
    run_id = await worker.open_run("Read a file.")
    assert (await database.run(run_id)).task == "Read a file."


async def test_a_run_that_cannot_be_stored_is_refused(
    nats_client: Client, worker: WorkerConnection, subject_prefix: str
) -> None:
    async def fail(task: str) -> UUID:
        raise RuntimeError(task)

    await answer_requests(nats_client, subject_prefix, fail)
    with pytest.raises(RunRefusedError, match="cannot store a run"):
        await worker.open_run("private words")


async def test_a_broken_request_is_refused_without_its_content(
    nats_client: Client,
    nats_address: str,
    nats_worker: tuple[str, str],
    database: Database,
    subject_prefix: str,
) -> None:
    await answer_requests(nats_client, subject_prefix, database.open_run)
    user, password = nats_worker
    bare = await nats.connect(nats_address, user=user, password=password)
    try:
        message = await bare.request(
            open_run_subject(subject_prefix), b'{"private": 1}', timeout=2
        )
    finally:
        await bare.close()
    answer = answer_from_bytes(message.data)
    assert isinstance(answer, RunRefused)
    assert "private" not in answer.reason
    assert await database.runs() == []


@pytest.mark.parametrize("reply", ["{prefix}.events.a.b", "_INBOX_SERVER.a"])
async def test_a_worker_cannot_send_the_reply_elsewhere(
    reply: str,
    nats_client: Client,
    nats_address: str,
    nats_worker: tuple[str, str],
    stream: str,
    subject_prefix: str,
) -> None:
    tasks: list[str] = []

    async def open_run(task: str) -> UUID:
        tasks.append(task)
        return uuid4()

    await answer_requests(nats_client, subject_prefix, open_run)
    user, password = nats_worker
    bare = await nats.connect(nats_address, user=user, password=password)
    try:
        await bare.publish(
            open_run_subject(subject_prefix),
            request_to_bytes(OpenRun(task="elsewhere")),
            reply=reply.format(prefix=subject_prefix),
        )
        # The requests are answered in their order.
        await bare.request(
            open_run_subject(subject_prefix),
            request_to_bytes(OpenRun(task="open")),
            timeout=2,
        )
    finally:
        await bare.close()
    assert tasks == ["open"]
    info = await nats_client.jetstream().stream_info(stream)
    assert info.state.messages == 0


async def test_a_refused_connection_does_not_name_the_password(
    nats_address: str,
) -> None:
    wrong = uuid4().hex
    with pytest.raises(MessagingError) as failure:
        async with connect(nats_address, "server", wrong, timeout=0.3):
            pass
    assert wrong not in str(failure.value)
