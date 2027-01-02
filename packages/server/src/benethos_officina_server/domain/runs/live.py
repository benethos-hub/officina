"""Tell the open connections of the web interface what is new.

A listener is told that something is new, not what. It reads the rest from
the storage at its own pace. A slow listener then holds up nobody and
nothing piles up for it. The sign of a running request is in no storage. So it is
handed on itself, and a listener gets only the newest one of each agent.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncGenerator, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from typing import Literal, TypeAlias
from uuid import UUID

from benethos_officina_common.messaging.signs import SIGN_LASTS, RequestSign
from benethos_officina_server.domain.rights import may_see
from benethos_officina_server.domain.runs.reading import (
    Agent,
    HeldLine,
    PausedForPerson,
    Reader,
    StoredEvent,
    WaitingForPerson,
    WaitingResult,
)

# How many events a listener reads at a time.
_PAGE = 100

_log = logging.getLogger(__name__)

# What to set when something is new, by the id that it is about.
_Events: TypeAlias = dict[UUID, set[asyncio.Event]]
# Everything that waits for a person, but for the points of a memory.
_Waiting: TypeAlias = tuple[
    list[WaitingForPerson],
    list[PausedForPerson],
    list[HeldLine],
    list[WaitingResult],
]


@dataclass(frozen=True)
class _Shown:
    """The newest sign of a running request, and who gets it."""

    came: float
    sign: RequestSign
    # The user who alone sees its run.
    private_to: UUID | None
    project_id: UUID | None


@dataclass(frozen=True)
class Change:
    """Something is new or changed that a list shows."""

    what: Literal["run", "thread", "project", "waiting", "memory"]
    run_id: UUID | None = None
    thread_id: UUID | None = None
    project_id: UUID | None = None
    # The user who alone is told, since it is about a chat of that user.
    private_to: UUID | None = None


class Live:
    """What passes news on to the open connections, inside one process."""

    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self._followers: _Events = {}
        # What ends the open connections of each user.
        self._ends: _Events = {}
        self._listeners: set[Changes] = set()
        self._signs: dict[UUID, _Shown] = {}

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
            run = await self._reader.run_of_anybody(run_id)
            thread, project = run.thread_id, run.project_id
            self.put(Change("run", run.id, thread, project, run.private_to))

    def put(self, change: Change) -> None:
        """Pass on that a thread or a project is new or changed."""
        for listener in self._listeners:
            listener.put(change)

    def show(
        self,
        sign: RequestSign,
        private_to: UUID | None = None,
        project_id: UUID | None = None,
    ) -> None:
        """Pass on how far the answer to an agent is.

        ``private_to`` is the user who alone sees its run, and ``project_id`` is the
        project of that run. A run of a chat has none.
        """
        if sign.phase is None:
            self._signs.pop(sign.agent_id, None)
        else:
            shown = _Shown(time.monotonic(), sign, private_to, project_id)
            self._signs[sign.agent_id] = shown
        for listener in self._listeners:
            listener.show(sign, private_to, project_id)

    def _shown(self) -> list[_Shown]:
        """Return the signs that still count, with the time that went by since."""
        now = time.monotonic()
        self._signs = {
            agent: shown
            for agent, shown in self._signs.items()
            if now - shown.came < SIGN_LASTS
        }
        return [
            replace(
                shown,
                sign=shown.sign.model_copy(
                    update={"seconds": shown.sign.seconds + int(now - shown.came)}
                ),
            )
            for shown in self._signs.values()
        ]

    async def follow(
        self, run_id: UUID, after: int
    ) -> AsyncGenerator[StoredEvent | Agent]:
        """Give what a run holds and then everything new.

        These are its events after a position and its agents. An agent comes
        again each time it changed. Whether the reader sees the run is asked before.
        """
        sent: dict[UUID, Agent] = {}
        with _event_for(run_id, self._followers) as news:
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
    def changes(self, *, by: UUID) -> Iterator[Changes]:
        """Collect what changes from now on in the lists that a user sees."""
        changes = Changes(self._reader, by)
        for shown in self._shown():
            changes.show(shown.sign, shown.private_to, shown.project_id)
        self._listeners.add(changes)
        try:
            yield changes
        finally:
            self._listeners.discard(changes)

    def connection_of(self, user_id: UUID) -> AbstractContextManager[asyncio.Event]:
        """Count an open connection of a user. The event says that it has to end."""
        return _event_for(user_id, self._ends)

    def end_connections_of(self, user_id: UUID) -> None:
        """End every connection of a user who sees less from now on.

        That is so when an access to a project or a chat ends. No news could tell the
        page, since nothing of what the user does not see is passed on. So it joins
        again and loads what it shows anew.
        """
        for end in self._ends.get(user_id, ()):
            end.set()


@contextmanager
def _event_for(id_: UUID, events: _Events) -> Iterator[asyncio.Event]:
    """Keep an event under an id for as long as somebody waits for it."""
    event = asyncio.Event()
    waiting = events.setdefault(id_, set())
    waiting.add(event)
    try:
        yield event
    finally:
        waiting.discard(event)
        if not waiting:
            events.pop(id_, None)


class Changes:
    """The changes that one listener has not taken yet.

    A change that comes again before it was taken is given once. What waits for the
    user follows from many events. So the lists are read again after each of them,
    and only a difference counts. No event tells of a result on which a person decides,
    so a change of a thread or a project has them read too. What is private to another
    user than ``by`` is no change for this listener. Nor is what belongs to a project
    that ``by`` does not read. That is asked when a change or a sign is taken, so it
    holds at that moment.
    """

    def __init__(self, reader: Reader, by: UUID) -> None:
        self._reader = reader
        self._by = by
        self._changes: dict[Change, None] = {}
        # With the project of each.
        self._signs: dict[UUID, tuple[RequestSign, UUID | None]] = {}
        self._waiting: _Waiting = [], [], [], []
        self._look = False
        self._filled = asyncio.Event()

    def put(self, change: Change) -> None:
        if not may_see(self._by, change.private_to):
            return
        self._changes[change] = None
        if change.what in ("thread", "project"):
            self._look = True
        self._filled.set()

    def show(
        self,
        sign: RequestSign,
        private_to: UUID | None = None,
        project_id: UUID | None = None,
    ) -> None:
        """Take a sign in place of the one before it."""
        if not may_see(self._by, private_to):
            return
        self._signs[sign.agent_id] = sign, project_id
        self._filled.set()

    def look(self) -> None:
        """Say that the lists of what waits for a person can be other ones."""
        self._look = True
        self._filled.set()

    async def begin(self) -> None:
        """Read what waits now. A later difference is a change."""
        self._waiting = await self._read()

    async def _read(self) -> _Waiting:
        waiting = await self._reader.waiting(by=self._by)
        pauses = await self._reader.waiting_pauses(by=self._by)
        lines = await self._reader.held_lines(by=self._by)
        results = await self._reader.waiting_results(by=self._by)
        return waiting, pauses, lines, results

    async def next(self) -> Change | RequestSign:
        """Wait for the next change or sign and take it."""
        while True:
            if self._signs:
                sign, project_id = self._signs.pop(next(iter(self._signs)))
                if await self._reader.reads(project_id, by=self._by):
                    return sign
                continue
            if self._changes:
                change = next(iter(self._changes))
                del self._changes[change]
                if await self._reader.reads(change.project_id, by=self._by):
                    return change
                continue
            if self._look:
                self._look = False
                before, self._waiting = self._waiting, await self._read()
                if before != self._waiting:
                    return Change("waiting")
                continue
            self._filled.clear()
            await self._filled.wait()
