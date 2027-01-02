"""Read which users took part in the runs of a console, and what they said there.

A user takes part who enters a run, who writes a message that an agent takes, and who
answers a question.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, or_, select, union
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.tables.threads import (
    agents,
    calls,
    notices,
    person_messages,
    runs,
)
from benethos_officina_server.shared.runs import SaidToAgent

_TAKEN = person_messages.c.outcome == "taken"
_ANSWERED = calls.c.outcome == "answered"


class TakingPartTable:
    """The users in the runs of a console, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def said_to(self, agent_id: UUID) -> list[SaidToAgent]:
        """Return the messages that an agent took and its questions with the answers."""
        table = person_messages
        wrote = await self._connection.execute(
            select(table.c.by_user_id, table.c.text)
            .where(table.c.agent_id == agent_id, _TAKEN)
            .order_by(table.c.position)
        )
        answered = await self._connection.execute(
            select(calls.c.answered_by_user_id, calls.c.question, calls.c.result)
            .where(calls.c.agent_id == agent_id, _ANSWERED)
            .order_by(calls.c.step)
        )
        return [SaidToAgent(by, tuple(texts)) for by, *texts in (*wrote, *answered)]

    async def users_in(self, run_id: UUID) -> set[UUID]:
        """Return the users who took part in a run."""
        return await self._users(select(runs.c.id).where(runs.c.id == run_id))

    async def users_until(self, console: UUID, place: int) -> set[UUID]:
        """Return the users who took part in a console up to a run, or led to it.

        Those of the threads count too that the notices of these runs tell of, up to the
        run that each is about. Nothing says for whom the coordinator entered a run in a
        thread. It did so in a run of the console before, so that user is among these.
        """
        of_console = select(runs.c.id).where(
            runs.c.thread_id == console, runs.c.place <= place
        )
        about = runs.alias()
        before = and_(
            runs.c.thread_id == about.c.thread_id, runs.c.place <= about.c.place
        )
        told_of = (
            select(runs.c.id)
            .join(about, before)
            .join(notices, notices.c.about == about.c.id)
            .where(notices.c.run_id.in_(of_console))
        )
        every = or_(runs.c.id.in_(of_console), runs.c.id.in_(told_of))
        return await self._users(select(runs.c.id).where(every))

    async def _users(self, which: Select[tuple[Any]]) -> set[UUID]:
        """Return the users of some runs. What another agent said has none."""
        found = union(
            select(runs.c.entered_by_id).where(runs.c.id.in_(which)),
            select(person_messages.c.by_user_id)
            .join(agents, agents.c.id == person_messages.c.agent_id)
            .where(agents.c.run_id.in_(which), _TAKEN),
            select(calls.c.answered_by_user_id)
            .join(agents, agents.c.id == calls.c.agent_id)
            .where(agents.c.run_id.in_(which), _ANSWERED),
        )
        rows = await self._connection.scalars(found)
        return {one for one in rows if one is not None}
