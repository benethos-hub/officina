"""Hand the stored tasks to the workers.

A task is stored first and published after. What was not published, since
the server or the queue was away, is published later. A task to close a copy or to
bring a result in comes once more when it did not end for a long time.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import timedelta
from typing import Protocol
from uuid import UUID

from benethos_officina_common.messaging.turns import (
    AnyTask,
    CloseCopy,
    RemoveReadingCopy,
    Task,
)
from benethos_officina_server.data.storage.database import (
    Database,
    Transaction,
    is_of_database,
)
from benethos_officina_server.domain.bringing_in import bring_in_for
from benethos_officina_server.domain.copies import source_for
from benethos_officina_server.shared.records import StoredTask

_PAGE = 100
# When a task to close a copy or to bring a result in counts as lost. The queue can have
# lost it, or a worker did not understand it. The queue has to have forgotten its id by
# then.
_LOST_AFTER = timedelta(minutes=10)
_NOW = timedelta(0)
# How often the server looks for such tasks, in seconds.
_LOOK_EVERY = 60.0

_log = logging.getLogger(__name__)


class Queue(Protocol):
    """What keeps a task until a worker has confirmed it."""

    async def publish(self, task: AnyTask) -> None:
        """Hand over a task. The same task is kept once."""
        ...

    async def tell_stopped(self, agent_id: UUID) -> None:
        """Tell the worker that has an agent that it was stopped. Nothing keeps this."""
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

    async def tell_stopped(self, agents: tuple[UUID, ...]) -> None:
        """Tell the workers of agents that these were stopped.

        A worker that does not hear it learns of the stop with its next request.
        """
        for agent_id in agents:
            await self._queue.tell_stopped(agent_id)

    async def publish(self) -> None:
        """Publish every task that was not published yet.

        One that cannot be described waits for the next time and holds up no other.
        """
        failed: set[UUID] = set()
        while True:
            async with self._database.transaction() as data:
                stored = await data.tasks.unpublished(_PAGE, but=failed)
            for one in stored:
                try:
                    async with self._database.transaction() as data:
                        task = await _for_worker(data, one)
                except Exception as error:
                    if is_of_database(error):
                        raise
                    failed.add(one.id)
                    # Never the text of the error, since that can hold data.
                    _log.error(
                        "The task %s of the kind %s cannot be described: %s",
                        one.id,
                        one.kind,
                        type(error).__name__,
                    )
                    continue
                if task is None:
                    await self._end_empty(one)
                    continue
                await self._queue.publish(task)
                async with self._database.transaction() as data:
                    await data.tasks.mark_published(one.id)
            if len(stored) < _PAGE:
                return

    async def _end_empty(self, stored: StoredTask) -> None:
        """End a task with which a worker has nothing to do. It would hold others up."""
        async with self._database.transaction() as data:
            await data.runs.lock(stored.run_id)
            if await _for_worker(data, stored) is not None:
                return
            await data.tasks.end_one(stored.id)
        _log.warning("The task %s has nothing to bring in. It ends.", stored.id)

    async def turns_are_lost(self) -> None:
        """Let each task for a turn that has not ended be published again.

        This is for a queue that has lost everything. A worker can still be at work on
        such a turn. Another one takes it over then, as from a worker that is gone. The
        tasks of other kinds come again by themselves, or nobody waits for them.
        """
        async with self._database.transaction() as data:
            await data.tasks.forget_published("turn", _NOW)

    async def find_lost(self) -> None:
        """Let some tasks be published again when they count as lost.

        The agent above and the next run of the thread wait for a copy that is to be
        closed, and the other results of the project for one that is to be brought in. A
        worker that gets such a task twice does no harm the second time.
        """
        async with self._database.transaction() as data:
            await data.tasks.forget_published("close_copy", _LOST_AFTER)
            await data.tasks.forget_published("bring_in", _LOST_AFTER)

    async def run(self, stop: asyncio.Event, *, interval: float = 5.0) -> None:
        """Publish at the start, for each new task and at intervals.

        After ``stop`` is set it ends with the next of these. The interval is
        for what could not be published before.
        """
        clock, look_at = asyncio.get_running_loop().time, 0.0
        while not stop.is_set():
            self._new.clear()
            try:
                if clock() >= look_at:
                    look_at = clock() + _LOOK_EVERY
                    await self.find_lost()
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
