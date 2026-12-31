"""A worker takes its tasks, also when NATS goes away while it does so."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from nats.errors import ConnectionClosedError, ConnectionReconnectingError

from benethos_officina_worker.connection.errors import ServerAwayError, broken
from benethos_officina_worker.connection.tasks import Tasks
from benethos_officina_worker.shared.errors import ConnectionGoneError
from benethos_officina_worker.turns import worker as module
from benethos_officina_worker.turns.presence import Presence
from benethos_officina_worker.turns.worker import Worker
from given_copies import reading_of


class Connection:
    """Raises these errors for the first tasks. After that it stops the worker."""

    def __init__(self, *errors: Exception) -> None:
        self._errors = list(errors)
        self.asked = 0
        self.stop = asyncio.Event()

    async def next_task(self, wait: float) -> Any:
        self.asked += 1
        if self._errors:
            raise self._errors.pop(0)
        self.stop.set()

    async def send_worker_sign(self, sign: Any) -> None:
        return None


class BadTask:
    """A task that does not follow the contract, from a queue that goes away then."""

    data = b"no task"

    def jetstream(self) -> Any:
        return self

    async def pull_subscribe_bind(self, *_: Any) -> Any:
        return self

    async def fetch(self, *_: Any, **__: Any) -> list[Any]:
        return [self]

    async def term(self) -> None:
        raise ConnectionReconnectingError


async def _run(connection: Any, folder: Path) -> None:
    model_for: Any = None
    async with asyncio.timeout(20):
        await Worker(connection, model_for, reading_of(folder)).run(connection.stop)


async def test_a_worker_ends_when_its_connection_is_closed_for_good(
    tmp_path: Path,
) -> None:
    connection = Connection(broken(ConnectionClosedError()))
    with pytest.raises(ConnectionGoneError, match="for good"):
        await _run(connection, tmp_path)
    assert connection.asked == 1


class Held:
    """A task that is reported as in progress."""

    async def in_progress(self) -> None:
        return None


def _in_progress() -> Any:
    held: Any = Held()
    return module._in_progress(held, 60)


def _shown() -> Any:
    async def send(_: Any) -> None:
        return None

    sign: Any = SimpleNamespace(model_copy=lambda update: None)
    presence = Presence(sign, lambda: (None, None), send)
    return presence.shown()


@pytest.mark.parametrize("block", [_in_progress, _shown])
@pytest.mark.parametrize("steps", range(4))
async def test_a_stop_is_not_lost_while_a_block_ends(
    block: Callable[[], Any], steps: int
) -> None:
    answer: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    went_on = False

    async def work() -> None:
        nonlocal went_on
        async with block():
            await answer
        await asyncio.sleep(0.01)
        went_on = True

    working = asyncio.create_task(work())
    await asyncio.sleep(0.01)
    answer.set_result(None)
    for _ in range(steps):
        await asyncio.sleep(0)
    working.cancel()
    with pytest.raises(asyncio.CancelledError):
        await working
    assert not went_on


async def test_a_bad_task_that_cannot_be_dropped_is_a_lost_connection() -> None:
    client: Any = BadTask()
    with pytest.raises(ServerAwayError):
        await Tasks(client, "officina", 1).next(1)


async def test_a_worker_goes_on_while_its_connection_is_opened_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_AFTER_FAILURE", 0)
    away = broken(ConnectionReconnectingError())
    assert isinstance(away, ServerAwayError)
    connection = Connection(away, away)
    await _run(connection, tmp_path)
    assert connection.asked == 3
