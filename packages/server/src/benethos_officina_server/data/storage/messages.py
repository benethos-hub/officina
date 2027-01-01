"""Read and write what persons wrote to the agents."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.turns import PersonMessage
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.threads import (
    agents,
    person_messages,
    runs,
)
from benethos_officina_server.shared.messages import (
    MessageOfRun,
    MessageOutcome,
    WaitingMessage,
)


class PersonMessageTable:
    """The messages of persons, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(
        self, agent_id: UUID, message: PersonMessage, by: UUID | None = None
    ) -> None:
        """Store a message. The agent never learns which user wrote it."""
        await self._connection.execute(
            insert(person_messages).values(
                agent_id=agent_id, by_user_id=by, **message.model_dump()
            )
        )

    async def waiting(
        self, agent_id: UUID, limit: int | None = None
    ) -> list[PersonMessage]:
        """Return the messages that the agent did not take yet, in their order."""
        table = person_messages
        rows = await self._connection.execute(
            select(*by_key(table.c.id, table.c.text, table.c.time))
            .where(table.c.agent_id == agent_id, table.c.outcome.is_(None))
            .order_by(table.c.position)
            .limit(limit)
        )
        return [PersonMessage.model_validate(dict(row._mapping)) for row in rows]

    async def taken(self, agent_id: UUID) -> list[str]:
        """Return the texts of the messages that an agent took, in their order."""
        table = person_messages
        rows = await self._connection.execute(
            select(table.c.text)
            .where(table.c.agent_id == agent_id, table.c.outcome == "taken")
            .order_by(table.c.position)
        )
        return list(rows.scalars())

    async def held_by(self, agent_id: UUID) -> list[PersonMessage]:
        """Return the messages that a step of an agent holds, in their order."""
        table = person_messages
        rows = await self._connection.execute(
            select(*by_key(table.c.id, table.c.text, table.c.time))
            .where(table.c.agent_id == agent_id, table.c.outcome == "taken")
            .order_by(table.c.position)
        )
        return [PersonMessage.model_validate(dict(row._mapping)) for row in rows]

    async def waiting_in(self, run_id: UUID) -> dict[UUID, tuple[WaitingMessage, ...]]:
        """Return what waits in a run, by the agent that it is for."""
        table = person_messages
        rows = await self._connection.execute(
            select(
                *by_key(table.c.agent_id, table.c.id, table.c.text, table.c.time),
                named(table.c.by_user_id, "by_user"),
            )
            .join(agents, agents.c.id == table.c.agent_id)
            .where(agents.c.run_id == run_id, table.c.outcome.is_(None))
            .order_by(table.c.position)
        )
        found: dict[UUID, tuple[WaitingMessage, ...]] = {}
        for row in rows:
            message = PersonMessage(id=row.id, text=row.text, time=row.time)
            one = WaitingMessage(message, user_in(row.by_user))
            found[row.agent_id] = (*found.get(row.agent_id, ()), one)
        return found

    async def of_thread(self, thread_id: UUID) -> list[MessageOfRun]:
        """Return all that persons wrote to the agents of a thread, in its order."""
        table = person_messages
        rows = await self._connection.execute(
            select(
                agents.c.run_id,
                *by_key(table.c.text, table.c.time, table.c.outcome),
                named(table.c.by_user_id, "by_user"),
            )
            .join(agents, agents.c.id == table.c.agent_id)
            .join(runs, runs.c.id == agents.c.run_id)
            .where(runs.c.thread_id == thread_id)
            .order_by(table.c.position)
        )
        return [
            MessageOfRun(**{**row._mapping, "by_user": user_in(row.by_user)})
            for row in rows
        ]

    async def end(
        self, agent_id: UUID, ids: Sequence[UUID], outcome: MessageOutcome
    ) -> None:
        """Note what became of messages of an agent. One that has ended stays."""
        table = person_messages
        await self._connection.execute(
            update(table)
            .where(table.c.agent_id == agent_id, table.c.id.in_(ids))
            .where(table.c.outcome.is_(None))
            .values(outcome=outcome)
        )
