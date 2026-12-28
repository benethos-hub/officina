"""Tell the open connections of the web interface what is new.

A listener is told that something is new, not what. It reads the rest from
the storage at its own pace. A slow listener then holds up nobody and
nothing piles up for it.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Iterator
from contextlib import contextmanager
from uuid import UUID

from agent_xt_server.domain.runs import Run, RunReader, StoredEvent, changes_state

# How many events a listener reads at a time.
_PAGE = 100


class Live:
    """What passes new events and changed runs on, inside one process."""

    def __init__(self, reader: RunReader) -> None:
        self._reader = reader
        self._waiting_for_events: dict[UUID, set[asyncio.Event]] = {}
        self._changed_runs: set[ChangedRuns] = set()

    async def event_stored(self, stored: StoredEvent) -> None:
        """Pass on an event that is in the storage."""
        run_id = stored.event.run_id
        for news in self._waiting_for_events.get(run_id, ()):
            news.set()
        if changes_state(stored.event.kind):
            await self.run_changed(run_id)

    async def run_changed(self, run_id: UUID) -> None:
        """Pass on a run that was opened or has another state."""
        if self._changed_runs:
            run = await self._reader.run(run_id)
            for changed in self._changed_runs:
                changed.put(run)

    async def events(self, run_id: UUID, after: int) -> AsyncGenerator[StoredEvent]:
        """Give the stored events after a position and then each new one."""
        with self._news_of(run_id) as news:
            while True:
                # Cleared before reading. An event that is stored meanwhile
                # sets it again and is read in the next round.
                news.clear()
                page = await self._reader.events(run_id, after, _PAGE)
                for stored in page:
                    yield stored
                    after = stored.position
                if len(page) < _PAGE:
                    await news.wait()

    @contextmanager
    def changed_runs(self) -> Iterator[ChangedRuns]:
        """Collect each run that is opened or changes its state from now on."""
        changed = ChangedRuns()
        self._changed_runs.add(changed)
        try:
            yield changed
        finally:
            self._changed_runs.discard(changed)

    @contextmanager
    def _news_of(self, run_id: UUID) -> Iterator[asyncio.Event]:
        news = asyncio.Event()
        listeners = self._waiting_for_events.setdefault(run_id, set())
        listeners.add(news)
        try:
            yield news
        finally:
            listeners.discard(news)
            if not listeners:
                self._waiting_for_events.pop(run_id, None)


class ChangedRuns:
    """The changed runs that one listener has not taken yet.

    A listener that is slower than the changes of a run gets its newest
    state only.
    """

    def __init__(self) -> None:
        self._runs: dict[UUID, Run] = {}
        self._filled = asyncio.Event()

    def put(self, run: Run) -> None:
        self._runs[run.id] = run
        self._filled.set()

    async def next(self) -> Run:
        """Wait for the next changed run and take it."""
        while not self._runs:
            self._filled.clear()
            await self._filled.wait()
        return self._runs.pop(next(iter(self._runs)))
