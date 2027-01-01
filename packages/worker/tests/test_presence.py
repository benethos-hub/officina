"""A worker says that it is there and what it can do."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from nats.aio.client import Client
from pydantic_ai.messages import ModelResponse, TextPart

from benethos_officina_common.messages import from_bytes
from benethos_officina_common.messaging.signs import WorkerSign
from benethos_officina_common.messaging.subjects import show_worker
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.turns.presence import Presence, sign_of

SIGN = WorkerSign(
    worker_id=uuid4(),
    models=("default",),
    searches_web=False,
    runs_commands=False,
    repositories=True,
)


class Sent(list[WorkerSign]):
    """The signs that went out."""

    async def send(self, sign: WorkerSign) -> None:
        self.append(sign)

    async def until(self, count: int) -> None:
        async with asyncio.timeout(5):
            while len(self) < count:
                await asyncio.sleep(0.005)


def _presence(sent: Sent) -> Presence:
    return Presence(SIGN, sent.send, interval=0.01)


async def test_signs_go_out_until_the_worker_leaves() -> None:
    sent = Sent()
    async with _presence(sent).shown():
        await sent.until(3)
    assert set(sent[:-1]) == {SIGN}
    assert sent[-1] == SIGN.model_copy(update={"leaves": True})
    count = len(sent)
    await asyncio.sleep(0.03)
    assert len(sent) == count


async def test_a_sign_that_fails_ends_no_worker() -> None:
    tried = []

    async def send(sign: WorkerSign) -> None:
        tried.append(sign)
        if len(tried) == 1:
            raise RuntimeError("private words")

    presence = Presence(SIGN, send, interval=0.01)
    async with presence.shown(), asyncio.timeout(5):
        while len(tried) < 3:
            await asyncio.sleep(0.005)


def test_a_worker_says_what_it_was_started_with(tmp_path: Path) -> None:
    bare = Copies(Repositories(), None)
    sign = sign_of(["b", "a", " no id"], bare, searches=True)
    assert (sign.models, sign.searches_web) == (("a", "b"), True)
    assert not sign.runs_commands
    assert not sign.repositories

    copies = Copies(Repositories(tmp_path), tmp_path)
    sign = sign_of([], copies, searches=False)
    assert sign.repositories
    # Without containers no command runs.
    assert not sign.runs_commands


@pytest.fixture
async def signs(server: Client, subject_prefix: str) -> AsyncIterator[Any]:
    yield await server.subscribe(show_worker(subject_prefix))


async def test_a_worker_may_send_its_sign(
    worker: WorkerConnection, server: Client, signs: Any
) -> None:
    await server.flush()
    await worker.send_worker_sign(SIGN)
    message = await signs.next_msg(timeout=5)
    assert from_bytes(WorkerSign, message.data) == SIGN
    await worker._client.close()
    # Nobody is stopped by one that cannot be sent.
    await worker.send_worker_sign(SIGN)


async def test_the_server_knows_the_worker_that_runs(
    api: httpx.AsyncClient,
    run_worker: Callable[..., AbstractAsyncContextManager[asyncio.Event]],
    tmp_path: Path,
) -> None:
    async def workers() -> Any:
        return (await api.get("/api/state")).json()["workers"]

    def answer(*_: Any) -> ModelResponse:
        return ModelResponse([TextPart("Done.")])

    async with run_worker(answer, tmp_path, bare=True), asyncio.timeout(10):
        while not (there := await workers()):
            await asyncio.sleep(0.05)
        assert (len(there), there[0]["can"]) == (1, [])
        state = (await api.get("/api/state")).json()
        assert (state["nats_answers"], state["tasks_waiting"]) == (True, 0)
    async with asyncio.timeout(10):
        while await workers():
            await asyncio.sleep(0.05)
