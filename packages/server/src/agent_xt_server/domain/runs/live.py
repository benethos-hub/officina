"""Tell the open connections of the web interface what is new.

A listener is told that something is new, not what. It reads the rest from
the storage at its own pace. A slow listener then holds up nobody and
nothing piles up for it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, Iterator
from contextlib import contextmanager
from uuid import UUID

from agent_xt_server.domain.runs.reading import Agent, Reader, Run, StoredEvent

# How many events a listener reads at a time.
_PAGE = 100

_log = logging.getLogger(__name__)


class Live:
    """What passes new events and changed runs on, inside one process."""

    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self._followers: dict[UUID, set[asyncio.Event]] = {}
        self._changed_runs: set[ChangedRuns] = set()

    async def tell(self, run_id: UUID, *, run_changed: bool) -> None:
        """Pass on that something about a run is stored.

        ``run_changed`` says that the run is new or has another state. A
        failure here is logged and undoes nothing, since all is stored.
        """
        for news in self._followers.get(run_id, ()):
            news.set()
        if run_changed:
            try:
                await self._pass_on(run_id)
            except Exception as error:
                _log.error("A run was not passed on: %s", type(error).__name__)

    async def _pass_on(self, run_id: UUID) -> None:
        if self._changed_runs:
            run = await self._reader.run(run_id)
            for changed in self._changed_runs:
                changed.put(run)

    async def follow(
        self, run_id: UUID, after: int
    ) -> AsyncGenerator[StoredEvent | Agent]:
        """Give what a run holds and then everything new.

        These are its events after a position and its agents. An agent comes
        again each time it changed.
        """
        sent: dict[UUID, Agent] = {}
        with self._news_of(run_id) as news:
            while True:
                # Cleared before reading. An event that is stored meanwhile
                # sets it again and is read in the next round.
                news.clear()
                page = await self._reader.events(run_id, after, _PAGE)
                for stored in page:
                    yield stored
                    after = stored.position
                if len(page) == _PAGE:
                    continue
                for agent in await self._reader.agents(run_id):
                    if sent.get(agent.id) != agent:
                        sent[agent.id] = agent
                        yield agent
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
        listeners = self._followers.setdefault(run_id, set())
        listeners.add(news)
        try:
            yield news
        finally:
            listeners.discard(news)
            if not listeners:
                self._followers.pop(run_id, None)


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
