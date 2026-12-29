"""Read and write what persons wrote to the agents."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from agent_xt_common.messaging.turns import PersonMessage
from agent_xt_server.data.storage.tables import person_messages


class PersonMessageTable:
    """The messages of persons, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, agent_id: UUID, message: PersonMessage) -> None:
        await self._connection.execute(
            insert(person_messages).values(agent_id=agent_id, **message.model_dump())
        )

    async def waiting(
        self, agent_id: UUID, limit: int | None = None
    ) -> list[PersonMessage]:
        """Return the messages that the agent did not take yet, in their order."""
        table = person_messages
        rows = await self._connection.execute(
            select(table.c.id, table.c.text, table.c.time)
            .where(table.c.agent_id == agent_id, table.c.outcome.is_(None))
            .order_by(table.c.position)
            .limit(limit)
        )
        return [PersonMessage.model_validate(dict(row._mapping)) for row in rows]

    async def end(
        self, agent_id: UUID, ids: Sequence[UUID], outcome: Literal["taken", "returned"]
    ) -> None:
        """Note what became of messages of an agent. One that has ended stays."""
        table = person_messages
        await self._connection.execute(
            update(table)
            .where(table.c.agent_id == agent_id, table.c.id.in_(ids))
            .where(table.c.outcome.is_(None))
            .values(outcome=outcome)
        )
