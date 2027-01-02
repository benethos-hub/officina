"""Let the agents go on that are paused."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.states import AgentState
from benethos_officina_server.data.storage.database import (
    Database,
    Transaction,
    is_of_database,
)
from benethos_officina_server.domain.repeating import repeat
from benethos_officina_server.domain.rights import NotAllowedError, Right
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import (
    UnknownReceiverError,
    lock_run_of,
)
from benethos_officina_server.shared.runs import Agent

_log = logging.getLogger(__name__)


class NotPausedError(Exception):
    """The agent is not paused, or not any more."""


class Pauses:
    """Ends the pauses, each at its time or when a person asks for it."""

    def __init__(self, database: Database, live: Live, tasks: Tasks) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks

    async def go_on(self, agent_id: UUID, *, by: UUID) -> None:
        """Let a paused agent go on now. ``by`` is the user who asks for it.

        Raise ``UnknownReceiverError``, ``NotAllowedError`` or ``NotPausedError``.
        """
        async with self._database.transaction() as data:
            run = await lock_run_of(data, agent_id, Right.OPERATE, by=by)
            agent = await data.agents.lock(agent_id)
            if agent is None:
                raise UnknownReceiverError(str(agent_id))
            if agent.state != AgentState.PAUSED:
                raise NotPausedError(str(agent_id))
            await _go_on(data, agent, by)
        await self._tell(run.id)

    async def every_go_on(self, reason: PauseReason, *, by: UUID) -> None:
        """Let all agents go on now that are paused for a reason.

        These are those on which the user ``by`` decides. Each goes on by itself. So one
        whose pause ended meanwhile holds up no other, and neither does one to which
        ``by`` lost the access.
        """
        async with self._database.transaction() as data:
            found = await data.waiting_pauses.with_reason(reason, by=by)
        for agent_id in found:
            with suppress(NotPausedError, UnknownReceiverError, NotAllowedError):
                await self.go_on(agent_id, by=by)

    async def end_due(self) -> None:
        """Let every agent go on whose time has come.

        One that cannot holds up no other, and the server tries it again later.
        """
        now = datetime.now(UTC)
        async with self._database.transaction() as data:
            due = await data.agents.due(now)
        for run_id, agent_id in due:
            try:
                await self._end_one(run_id, agent_id, now)
            except Exception as error:
                if is_of_database(error):
                    raise
                # Never the text of the error, since that can hold data.
                name = type(error).__name__
                _log.error("The paused agent %s did not go on: %s", agent_id, name)

    async def _end_one(self, run_id: UUID, agent_id: UUID, now: datetime) -> None:
        async with self._database.transaction() as data:
            await data.runs.lock(run_id)
            agent = await data.agents.lock(agent_id)
            # A person can have been faster, or somebody stopped it.
            if agent is None or not _is_due(agent, now):
                return
            await _go_on(data, agent, None)
        await self._tell(run_id)

    async def run(self, stop: asyncio.Event, *, interval: float = 60.0) -> None:
        """Look at intervals who goes on, until ``stop`` is set."""
        failure = "No paused agent went on"
        await repeat(self.end_due, stop, interval=interval, failure=failure)

    async def _tell(self, run_id: UUID) -> None:
        self._tasks.wake()
        await self._live.tell(run_id, run_changed=False)


def _is_due(agent: Agent, now: datetime) -> bool:
    return (
        agent.state == AgentState.PAUSED
        and agent.goes_on_at is not None
        and agent.goes_on_at <= now
    )


async def _go_on(data: Transaction, agent: Agent, by: UUID | None) -> None:
    """Store a task for the next turn. The run and the agent are locked."""
    ready = replace(agent, state=AgentState.READY, goes_on_at=None, went_on_by_id=by)
    await data.agents.change(ready)
    await data.tasks.add(uuid4(), agent.id, "turn")
