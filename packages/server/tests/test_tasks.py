"""A stored task reaches the queue, also after a failure."""

from __future__ import annotations

import asyncio

import pytest

from benethos_officina_common.messaging.turns import Task
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks


class Queue:
    """Refuses as many tasks as it is told to and keeps the others."""

    def __init__(self, refuse: int = 0) -> None:
        self.kept: list[Task] = []
        self._refuse = refuse
        self._changed = asyncio.Event()

    async def publish(self, task: Task) -> None:
        if self._refuse:
            self._refuse -= 1
            raise ConnectionError("private words")
        self.kept.append(task)
        self._changed.set()

    async def wait_for(self, count: int) -> None:
        async with asyncio.timeout(5):
            while len(self.kept) < count:
                self._changed.clear()
                await self._changed.wait()


async def test_each_task_is_published_once(
    database: Database, live: Live, catalog: Catalog
) -> None:
    queue = Queue()
    tasks = Tasks(database, queue)
    runs = Runs(database, live, tasks, catalog)
    started = [await runs.start(f"task {number}") for number in range(3)]
    await tasks.publish()
    await tasks.publish()
    assert [task.run_id for task in queue.kept] == started


async def test_a_new_task_is_published_without_waiting_for_the_interval(
    database: Database, live: Live, catalog: Catalog
) -> None:
    queue = Queue()
    tasks = Tasks(database, queue)
    runs = Runs(database, live, tasks, catalog)
    before = await runs.start("before the start")
    stop = asyncio.Event()
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        group.create_task(tasks.run(stop, interval=60))
        await queue.wait_for(1)
        after = await runs.start("after the start")
        await queue.wait_for(2)
        stop.set()
        tasks.wake()
    assert [task.run_id for task in queue.kept] == [before, after]


async def test_a_task_that_was_not_published_is_published_later(
    database: Database, live: Live, catalog: Catalog, caplog: pytest.LogCaptureFixture
) -> None:
    queue = Queue(refuse=2)
    tasks = Tasks(database, queue)
    run_id = await Runs(database, live, tasks, catalog).start("a task")
    stop = asyncio.Event()
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        group.create_task(tasks.run(stop, interval=0.02))
        await queue.wait_for(1)
        stop.set()
    assert [task.run_id for task in queue.kept] == [run_id]
    assert "ConnectionError" in caplog.text
    assert "private" not in caplog.text
