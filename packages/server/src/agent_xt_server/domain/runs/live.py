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
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from agent_xt_server.domain.runs.reading import (
    Agent,
    Reader,
    StoredEvent,
    WaitingForPerson,
)

# How many events a listener reads at a time.
_PAGE = 100

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Change:
    """Something is new or changed that a list shows."""

    what: Literal["run", "thread", "project", "waiting"]
    run_id: UUID | None = None
    thread_id: UUID | None = None
    project_id: UUID | None = None


class Live:
    """What passes news on to the open connections, inside one process."""

    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self._followers: dict[UUID, set[asyncio.Event]] = {}
        self._listeners: set[Changes] = set()

    async def tell(self, run_id: UUID, *, run_changed: bool) -> None:
        """Pass on that something about a run is stored.

        ``run_changed`` says that the run is new or has another state. A
        failure here is logged and undoes nothing, since all is stored.
        """
        for news in self._followers.get(run_id, ()):
            news.set()
        for listener in self._listeners:
            listener.look()
        if run_changed:
            try:
                await self._pass_on(run_id)
            except Exception as error:
                _log.error("A run was not passed on: %s", type(error).__name__)

    async def _pass_on(self, run_id: UUID) -> None:
        if self._listeners:
            run = await self._reader.run(run_id)
            self.put(Change("run", run.id, run.thread_id, run.project_id))

    def put(self, change: Change) -> None:
        """Pass on that a thread or a project is new or changed."""
        for listener in self._listeners:
            listener.put(change)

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
    def changes(self) -> Iterator[Changes]:
        """Collect what changes in the lists from now on."""
        changes = Changes(self._reader)
        self._listeners.add(changes)
        try:
            yield changes
        finally:
            self._listeners.discard(changes)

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


class Changes:
    """The changes that one listener has not taken yet.

    A change that comes again before it was taken is given once. What waits for a
    person follows from many events. So the list is read again after each of them,
    and only a difference counts.
    """

    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self._changes: dict[Change, None] = {}
        self._waiting: list[WaitingForPerson] = []
        self._look = False
        self._filled = asyncio.Event()

    def put(self, change: Change) -> None:
        self._changes[change] = None
        self._filled.set()

    def look(self) -> None:
        """Say that the list of what waits for a person can be another one."""
        self._look = True
        self._filled.set()

    async def begin(self) -> None:
        """Read what waits now. A later difference is a change."""
        self._waiting = await self._reader.waiting()

    async def next(self) -> Change:
        """Wait for the next change and take it."""
        while True:
            if self._changes:
                change = next(iter(self._changes))
                del self._changes[change]
                return change
            if self._look:
                self._look = False
                before, self._waiting = self._waiting, await self._reader.waiting()
                if before != self._waiting:
                    return Change("waiting")
                continue
            self._filled.clear()
            await self._filled.wait()
