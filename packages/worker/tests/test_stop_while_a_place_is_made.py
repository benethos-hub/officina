"""A place that a worker makes while its agent is stopped does not stay."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.messaging.turns import AnyTask, CloseCopy, Workplace
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.turns.closing import close_copy, let_go
from given_copies import copies_of
from given_messages import given

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
TasksLeft = Callable[[], Awaitable[list[AnyTask]]]

ENGINEER, READER = "engineer", "dispatcher"


def _answers(_: list[ModelMessage], __: AgentInfo) -> ModelResponse:
    return ModelResponse([TextPart("Done.")])


class Held:
    """Holds up a worker where it makes a place, until the test lets it go on."""

    def __init__(self) -> None:
        self.began = threading.Event()
        self.may_go_on = threading.Event()

    def hold(self, patch: pytest.MonkeyPatch, name: str) -> None:
        make = getattr(Copies, name)

        def later(*given: Any, **named: Any) -> Any:
            self.began.set()
            assert self.may_go_on.wait(60)
            return make(*given, **named)

        patch.setattr(Copies, name, later)


def _tells_of(patch: pytest.MonkeyPatch, name: str) -> threading.Event:
    """Return what is set once a worker is through with a part of its work."""
    does, done = getattr(Copies, name), threading.Event()

    def told(*given: Any, **named: Any) -> Any:
        try:
            return does(*given, **named)
        finally:
            done.set()

    patch.setattr(Copies, name, told)
    return done


@pytest.mark.parametrize("workers", [1, 2])
@pytest.mark.parametrize(
    ("kind", "made_by", "closed_by"),
    [
        (ENGINEER, "_clone", "let_go"),
        (READER, "for_reading", "remove_for_reading"),
    ],
)
async def test_a_place_that_is_made_during_a_stop_is_removed(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
    begin_on: BeginOn,
    tasks_left: TasksLeft,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    made_by: str,
    closed_by: str,
    workers: int,
) -> None:
    copies, held = tmp_path / "copies", Held()
    copies.mkdir()
    held.hold(monkeypatch, made_by)
    closed = _tells_of(monkeypatch, closed_by)
    async with AsyncExitStack() as running:
        for _ in range(workers):
            await running.enter_async_context(
                run_worker(_answers, trial_repository, copies)
            )
        try:
            run_id = await begin_on(trial_repository, "Count the spaces.", kind)
            assert await asyncio.to_thread(held.began.wait, 20)
            assert (await api.post(f"/api/runs/{run_id}/stop")).is_success
            if workers == 2:
                # The other one finds nothing to close and says so.
                assert await asyncio.to_thread(closed.wait, 20)
                async with asyncio.timeout(20):
                    while len(await tasks_left()) != 1:
                        await asyncio.sleep(0.05)
            else:
                # The sign for the stop reaches the worker.
                await asyncio.sleep(1)
        finally:
            held.may_go_on.set()
        async with asyncio.timeout(20):
            while await tasks_left():
                await asyncio.sleep(0.05)
    assert list(copies.iterdir()) == []


async def test_a_place_that_is_there_again_can_still_be_closed(
    trial_repository: Path, tmp_path: Path
) -> None:
    """It is made after another worker closed it and before that one is through."""
    folder = tmp_path / "copies"
    place = given(Workplace, owner=uuid4(), origin=None)
    folder.mkdir()
    copies = copies_of(trial_repository, folder)
    task = CloseCopy(id=uuid4(), run_id=uuid4(), source=None, workplace=place)
    await close_copy(copies, task, 1)
    copies.open(task.run_id, place, new=True)
    await let_go(copies, place)
    assert (await close_copy(copies, task, 1)).kept is None
    await let_go(copies, place)
    assert list(folder.iterdir()) == []
