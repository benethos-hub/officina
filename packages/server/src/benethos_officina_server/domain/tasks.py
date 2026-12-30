"""Hand the stored tasks to the workers.

A task is stored first and published after. What was not published, since
the server or the queue was away, is published later.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from typing import Protocol

from benethos_officina_common.messaging.turns import (
    AnyTask,
    CloseCopy,
    RemoveReadingCopy,
    Task,
)
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.bringing_in import bring_in_for
from benethos_officina_server.domain.copies import source_for
from benethos_officina_server.shared.records import StoredTask

_PAGE = 100

_log = logging.getLogger(__name__)


class Queue(Protocol):
    """What keeps a task until a worker has confirmed it."""

    async def publish(self, task: AnyTask) -> None:
        """Hand over a task. The same task is kept once."""
        ...


class Tasks:
    """Publishes the stored tasks."""

    def __init__(self, database: Database, queue: Queue) -> None:
        self._database = database
        self._queue = queue
        self._new = asyncio.Event()

    def wake(self) -> None:
        """Say that a new task is stored."""
        self._new.set()

    async def publish(self) -> None:
        """Publish every task that was not published yet."""
        while True:
            async with self._database.transaction() as data:
                stored = await data.tasks.unpublished(_PAGE)
                ready = {one.id: await _for_worker(data, one) for one in stored}
            for one in stored:
                if (task := ready[one.id]) is not None:
                    await self._queue.publish(task)
                async with self._database.transaction() as data:
                    await data.tasks.mark_published(one.id)
            if len(stored) < _PAGE:
                return

    async def run(self, stop: asyncio.Event, *, interval: float = 5.0) -> None:
        """Publish at the start, for each new task and at intervals.

        After ``stop`` is set it ends with the next of these. The interval is
        for what could not be published before.
        """
        while not stop.is_set():
            self._new.clear()
            try:
                await self.publish()
            except Exception as error:
                _log.warning("A task was not published: %s", type(error).__name__)
            with suppress(TimeoutError):
                async with asyncio.timeout(interval):
                    await self._new.wait()


async def _for_worker(data: Transaction, stored: StoredTask) -> AnyTask | None:
    source, workplace = await source_for(data, stored), stored.workplace
    if stored.kind == "bring_in":
        return await bring_in_for(data, stored, source)
    if stored.kind == "remove_reading_copy":
        return RemoveReadingCopy(id=stored.id, run_id=stored.run_id)
    if stored.kind == "close_copy" and workplace is not None:
        return CloseCopy(
            id=stored.id, run_id=stored.run_id, source=source, workplace=workplace
        )
    return Task(
        id=stored.id,
        run_id=stored.run_id,
        agent_id=stored.agent_id,
        source=source,
        workplace=workplace,
    )
