"""Read and write the calls that wait for something outside their turn."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Row, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.tables.threads import agents, calls
from benethos_officina_server.shared.records import StoredCall


class CallTable:
    """The calls, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, call: StoredCall) -> None:
        await self._connection.execute(
            insert(calls).values(
                agent_id=call.agent_id,
                step=call.step,
                call_id=call.call_id,
                child_id=call.child_id,
                outcome=call.outcome,
                result=call.result,
                command=call.command,
                reason=call.reason,
                question=call.question,
            )
        )

    async def one(self, agent_id: UUID, step: int, call_id: str) -> StoredCall | None:
        rows = await self._connection.execute(
            select(calls).where(
                calls.c.agent_id == agent_id,
                calls.c.step == step,
                calls.c.call_id == call_id,
            )
        )
        row = rows.one_or_none()
        return None if row is None else _call(row)

    async def newest(self, agent_id: UUID) -> list[StoredCall]:
        """Return the calls of the last answer of the model that has any."""
        last = (
            select(func.max(calls.c.step))
            .where(calls.c.agent_id == agent_id)
            .scalar_subquery()
        )
        rows = await self._connection.execute(
            select(calls)
            .where(calls.c.agent_id == agent_id, calls.c.step == last)
            .order_by(calls.c.call_id)
        )
        return [_call(row) for row in rows]

    async def waiting_for(self, child_id: UUID) -> StoredCall | None:
        """Return the call without a result that waits for an agent."""
        rows = await self._connection.execute(
            select(calls).where(calls.c.child_id == child_id, calls.c.outcome.is_(None))
        )
        row = rows.one_or_none()
        return None if row is None else _call(row)

    async def question_of(self, agent_id: UUID) -> StoredCall | None:
        """Return the question of an agent that has no answer yet."""
        rows = await self._connection.execute(
            select(calls).where(
                calls.c.agent_id == agent_id,
                calls.c.child_id.is_(None),
                calls.c.command.is_(None),
                calls.c.outcome.is_(None),
            )
        )
        row = rows.one_or_none()
        return None if row is None else _call(row)

    async def was_answered(self, agent_id: UUID) -> bool:
        """Say whether an agent got an answer to a question from above."""
        found = await self._connection.scalar(
            select(func.count()).where(
                calls.c.agent_id == agent_id,
                calls.c.child_id.is_(None),
                calls.c.outcome == "answered",
            )
        )
        return bool(found)

    async def asked(self, agent_id: UUID) -> int:
        """Return how many questions an agent sent to the level above."""
        found = await self._connection.scalar(
            select(func.count()).where(
                calls.c.agent_id == agent_id, calls.c.question.is_not(None)
            )
        )
        return found or 0

    async def answered(self, agent_id: UUID) -> list[StoredCall]:
        """Return the questions of an agent that the level above answered."""
        rows = await self._connection.execute(
            select(calls)
            .where(
                calls.c.agent_id == agent_id,
                calls.c.child_id.is_(None),
                calls.c.outcome == "answered",
            )
            .order_by(calls.c.step)
        )
        return [_call(row) for row in rows]

    async def commands_of(self, run_id: UUID) -> list[StoredCall]:
        """Return the commands of a run without a verdict, in a fixed order."""
        rows = await self._connection.execute(
            select(calls)
            .join(agents, agents.c.id == calls.c.agent_id)
            .where(
                agents.c.run_id == run_id,
                calls.c.command.is_not(None),
                calls.c.outcome.is_(None),
            )
            .order_by(calls.c.step, calls.c.call_id)
        )
        return [_call(row) for row in rows]

    async def set_result(
        self, call: StoredCall, outcome: str, result: str, by: UUID | None
    ) -> None:
        """Store what a call waited for. ``by`` is the user, when a person gave it."""
        await self._connection.execute(
            update(calls)
            .where(
                calls.c.agent_id == call.agent_id,
                calls.c.step == call.step,
                calls.c.call_id == call.call_id,
            )
            .values(outcome=outcome, result=result, answered_by_user_id=by)
        )


def _call(row: Row[*tuple[Any, ...]]) -> StoredCall:
    return StoredCall(
        agent_id=row.agent_id,
        step=row.step,
        call_id=row.call_id,
        child_id=row.child_id,
        outcome=row.outcome,
        result=row.result,
        command=row.command,
        reason=row.reason,
        question=row.question,
    )
