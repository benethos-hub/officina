"""A stored task reaches the queue, also after a failure."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import psycopg
import pytest
from sqlalchemy.exc import OperationalError

from benethos_officina_common.messaging.turns import (
    AnyTask,
    CloseCopy,
    CopyClosed,
    Source,
    Task,
)
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.copies import source_for
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.shared.records import StoredTask
from given_messages import given


class Queue:
    """Refuses as many tasks as it is told to and keeps the others."""

    def __init__(self, refuse: int = 0) -> None:
        self.kept: list[AnyTask] = []
        self._refuse = refuse
        self._changed = asyncio.Event()

    async def publish(self, task: AnyTask) -> None:
        if self._refuse:
            self._refuse -= 1
            raise ConnectionError("private words")
        self.kept.append(task)
        self._changed.set()

    async def tell_stopped(self, agent_id: UUID) -> None:
        """Tell nobody, since no test of this file is about it."""

    async def wait_for(self, count: int) -> None:
        async with asyncio.timeout(5):
            while len(self.kept) < count:
                self._changed.clear()
                await self._changed.wait()


def _begins(chats: Chats, user: UUID) -> Callable[[str], Awaitable[UUID]]:
    """Return what starts a run, which is the first of a new chat."""

    async def begin(text: str) -> UUID:
        chat = await chats.begin(text, by=user)
        (run,) = await chats.runs(chat.id, by=user)
        return run.id

    return begin


async def test_each_task_is_published_once(
    database: Database, live: Live, catalog: Catalog, signed_in: Any
) -> None:
    queue = Queue()
    tasks = Tasks(database, queue)
    begin = _begins(Chats(database, live, tasks, catalog), signed_in.user_id)
    started = [await begin(f"task {number}") for number in range(3)]
    await tasks.publish()
    await tasks.publish()
    assert [task.run_id for task in queue.kept] == started


async def test_a_new_task_is_published_without_waiting_for_the_interval(
    database: Database, live: Live, catalog: Catalog, signed_in: Any
) -> None:
    queue = Queue()
    tasks = Tasks(database, queue)
    begin = _begins(Chats(database, live, tasks, catalog), signed_in.user_id)
    before = await begin("before the start")
    stop = asyncio.Event()
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        group.create_task(tasks.run(stop, interval=60))
        await queue.wait_for(1)
        after = await begin("after the start")
        await queue.wait_for(2)
        stop.set()
        tasks.wake()
    assert [task.run_id for task in queue.kept] == [before, after]


async def test_a_task_that_was_not_published_is_published_later(
    database: Database,
    live: Live,
    catalog: Catalog,
    signed_in: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    queue = Queue(refuse=2)
    tasks = Tasks(database, queue)
    run_id = await _begins(Chats(database, live, tasks, catalog), signed_in.user_id)(
        "a task"
    )
    stop = asyncio.Event()
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        group.create_task(tasks.run(stop, interval=0.02))
        await queue.wait_for(1)
        stop.set()
    assert [task.run_id for task in queue.kept] == [run_id]
    assert "ConnectionError" in caplog.text
    assert "private" not in caplog.text


async def test_a_task_that_cannot_be_described_holds_up_no_other(
    database: Database,
    live: Live,
    catalog: Catalog,
    signed_in: Any,
    tables: str,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queue = Queue()
    tasks = Tasks(database, queue)
    begin = _begins(Chats(database, live, tasks, catalog), signed_in.user_id)
    bad, *good = [await begin(f"task {number}") for number in range(4)]
    with monkeypatch.context() as patch:

        async def fail_for_one(data: Transaction, stored: StoredTask) -> Source | None:
            if stored.run_id == bad:
                raise ValueError("private words")
            return await source_for(data, stored)

        patch.setattr("benethos_officina_server.domain.tasks.source_for", fail_for_one)
        # The bad one alone fills a page.
        patch.setattr("benethos_officina_server.domain.tasks._PAGE", 1)
        async with asyncio.timeout(10):
            await tasks.publish()
    assert [task.run_id for task in queue.kept] == good
    with psycopg.connect(tables) as connection:
        waiting = connection.execute("SELECT id FROM tasks WHERE published_at IS NULL")
        ((task_id,),) = waiting.fetchall()
    (record,) = caplog.records
    assert str(task_id) in record.getMessage()
    assert "ValueError" in record.getMessage()
    assert "private" not in caplog.text
    await tasks.publish()
    assert [task.run_id for task in queue.kept] == [*good, bad]


async def test_a_database_that_is_away_ends_the_round(
    database: Database,
    live: Live,
    catalog: Catalog,
    signed_in: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queue = Queue()
    tasks = Tasks(database, queue)
    begin = _begins(Chats(database, live, tasks, catalog), signed_in.user_id)
    for number in range(2):
        await begin(f"task {number}")
    asked = []

    async def ask_nothing(data: Transaction, stored: StoredTask) -> Source | None:
        asked.append(stored.id)
        away = Database("postgresql://127.0.0.1:1/x")
        await away.revision()
        return None

    monkeypatch.setattr("benethos_officina_server.domain.tasks.source_for", ask_nothing)
    with pytest.raises(OperationalError):
        await tasks.publish()
    assert len(asked) == 1


@pytest.mark.parametrize("family", ["engineer"], indirect=True)
async def test_a_task_to_close_a_copy_comes_again_when_it_counts_as_lost(
    family: Any,
    tasks: Tasks,
    closing: Closing,
    tables: str,
    published: list[Task],
    to_close: list[CloseCopy],
) -> None:
    async def look_after(minutes: int) -> int:
        """Look for lost tasks and return how often one to close a copy came so far."""
        with psycopg.connect(tables) as connection:
            connection.execute(
                "UPDATE tasks SET published_at = now() - make_interval(mins => %s)",
                [minutes],
            )
        await tasks.find_lost()
        await tasks.publish()
        return len(to_close)

    await family.spawn("a", "engineer")
    (child,) = await family.children()
    await family.begin(child)
    await family.fail(child)
    await tasks.publish()
    assert await look_after(9) == 1
    assert await look_after(11) == 2
    assert to_close[0] == to_close[1]
    # A turn is no such task. A second worker would take it from the first one.
    assert [one.agent_id for one in published] == [family.root, child]
    closed = given(CopyClosed, task=to_close[0].id, owner=child, branch=None, kept=None)
    await closing.closed(closed)
    assert await look_after(11) == 2


async def test_a_queue_that_lost_everything_gets_the_turns_again(
    database: Database, live: Live, catalog: Catalog, signed_in: Any, tables: str
) -> None:
    queue = Queue()
    tasks = Tasks(database, queue)
    begin = _begins(Chats(database, live, tasks, catalog), signed_in.user_id)
    ended, waits = [await begin(f"task {number}") for number in range(2)]
    await tasks.publish()
    with psycopg.connect(tables) as connection:
        connection.execute(
            "UPDATE tasks SET ended = true WHERE agent_id IN"
            " (SELECT id FROM agents WHERE run_id = %s)",
            [ended],
        )
    await tasks.turns_are_lost()
    await tasks.publish()
    assert [task.run_id for task in queue.kept] == [ended, waits, waits]


@pytest.mark.parametrize("family", ["engineer"], indirect=True)
async def test_the_server_looks_for_lost_tasks_when_it_starts(
    family: Any, tasks: Tasks, tables: str, to_close: list[CloseCopy]
) -> None:
    await family.fail(family.root)
    await tasks.publish()
    with psycopg.connect(tables) as connection:
        connection.execute("UPDATE tasks SET published_at = now() - interval '1 day'")
    stop = asyncio.Event()
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        group.create_task(tasks.run(stop, interval=60))
        while len(to_close) < 2:
            await asyncio.sleep(0.01)
        stop.set()
        tasks.wake()
