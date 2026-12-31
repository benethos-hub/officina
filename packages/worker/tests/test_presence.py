"""A worker says that it is there and what it can do."""

from __future__ import annotations

import asyncio
import threading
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
from benethos_officina_common.messaging.signs import MAX_LISTED, Below, WorkerSign
from benethos_officina_common.messaging.subjects import show_worker
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.folders import names_below
from benethos_officina_worker.turns.presence import Presence, folders_at, sign_of

UNKNOWN = Below(names=(), whole=False)
LISTED = Below(names=("lot",), whole=True)
SIGN = WorkerSign(
    worker_id=uuid4(),
    models=("default",),
    searches_web=False,
    runs_commands=False,
    reaches_disk=False,
    repositories=UNKNOWN,
    folders=None,
)


class Sent(list[WorkerSign]):
    """The signs that went out."""

    async def send(self, sign: WorkerSign) -> None:
        self.append(sign)

    async def until(self, count: int) -> None:
        async with asyncio.timeout(5):
            while len(self) < count:
                await asyncio.sleep(0.005)


def _presence(sent: Sent, list_folders: Any, **more: Any) -> Presence:
    return Presence(SIGN, list_folders, sent.send, interval=0.01, **more)


async def test_signs_go_out_until_the_worker_leaves() -> None:
    sent = Sent()
    async with _presence(sent, lambda: (LISTED, None)).shown():
        await sent.until(3)
    whole = SIGN.model_copy(update={"repositories": LISTED})
    assert set(sent[:-1]) == {whole}
    assert sent[-1] == SIGN.model_copy(update={"leaves": True})
    count = len(sent)
    await asyncio.sleep(0.03)
    assert len(sent) == count


async def test_a_disk_that_fails_silences_no_worker() -> None:
    sent = Sent()

    def fails() -> Any:
        raise PermissionError("private words")

    async with _presence(sent, fails).shown():
        await sent.until(2)
    assert set(sent[:-1]) == {SIGN}


async def test_a_disk_that_does_not_answer_is_asked_once() -> None:
    sent, asked, answers = Sent(), [], threading.Event()

    def hangs() -> Any:
        asked.append(1)
        answers.wait(5)
        return LISTED, None

    async with _presence(sent, hangs, disk_answers_within=0.01).shown():
        await sent.until(3)
        assert (set(sent), len(asked)) == ({SIGN}, 1)
        answers.set()
        async with asyncio.timeout(5):
            while sent[-1].repositories != LISTED:
                await asyncio.sleep(0.005)


async def test_a_sign_that_fails_ends_no_worker() -> None:
    tried = []

    async def send(sign: WorkerSign) -> None:
        tried.append(sign)
        if len(tried) == 1:
            raise RuntimeError("private words")

    presence = Presence(SIGN, lambda: (None, None), send, interval=0.01)
    async with presence.shown(), asyncio.timeout(5):
        while len(tried) < 3:
            await asyncio.sleep(0.005)


def test_only_what_a_project_can_name_is_listed(tmp_path: Path) -> None:
    for name in ("lot", "Plans", ".hidden", "two words", "a..b"):
        (tmp_path / name).mkdir()
    (tmp_path / "notes.txt").write_text("a")
    assert names_below(tmp_path) == Below(names=("Plans", "lot"), whole=True)
    with pytest.raises(FileNotFoundError):
        names_below(tmp_path / "missing")


def test_a_long_list_says_that_it_is_not_whole(tmp_path: Path) -> None:
    for number in range(MAX_LISTED + 1):
        (tmp_path / f"r{number}").mkdir()
    listed = names_below(tmp_path)
    assert (len(listed.names), listed.whole) == (MAX_LISTED, False)


def test_a_worker_says_what_it_was_started_with(tmp_path: Path) -> None:
    (tmp_path / "lot").mkdir()
    bare = Copies(Repositories(tmp_path), None)
    sign = sign_of(["b", "a", " no id"], bare, None, searches=True, disk=None)
    assert (sign.models, sign.searches_web) == (("a", "b"), True)
    assert (sign.runs_commands, sign.reaches_disk) == (False, False)
    assert (sign.repositories, sign.folders) == (None, None)
    assert folders_at(bare, None)() == (None, None)

    copies = Copies(Repositories(tmp_path, tmp_path), tmp_path)
    sign = sign_of([], copies, tmp_path, searches=False, disk=None)
    assert (sign.repositories, sign.folders) == (UNKNOWN, UNKNOWN)
    # Without containers no command runs.
    assert not sign.runs_commands
    assert folders_at(copies, tmp_path)() == (LISTED, LISTED)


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
