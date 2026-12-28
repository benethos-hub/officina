"""Read and write the runs and their events."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import Row, insert, select, update
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from agent_xt_common.events import Event, event_from_bytes
from agent_xt_server.data.address import with_driver
from agent_xt_server.data.records import Run, RunState, StoredEvent
from agent_xt_server.data.tables import events, runs


class NumberTakenError(Exception):
    """The number of an event is taken. The transaction is of no use after it."""


class Database:
    """The open database. ``close`` ends its connections."""

    def __init__(self, url: str) -> None:
        # The text of an error would hold tasks and results without
        # hide_parameters.
        self._engine = create_async_engine(
            with_driver(url),
            hide_parameters=True,
            # In another zone the first and the last times do not fit into
            # the type of Python.
            connect_args={"options": "-c timezone=UTC"},
        )

    async def close(self) -> None:
        await self._engine.dispose()

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Transaction]:
        """Open a transaction. An error inside takes back what it wrote."""
        async with self._engine.begin() as connection:
            yield Transaction(connection)


class Transaction:
    """The reads and writes inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add_run(self, run_id: UUID, task: str, state: RunState) -> None:
        await self._connection.execute(
            insert(runs).values(id=run_id, task=task, state=state)
        )

    async def lock_run(self, run_id: UUID) -> RunState | None:
        """Return the state of a run and hold back other writers until the end."""
        state = await self._connection.scalar(
            select(runs.c.state).where(runs.c.id == run_id).with_for_update()
        )
        return None if state is None else RunState(state)

    async def set_state(self, run_id: UUID, state: RunState) -> None:
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(state=state)
        )

    async def add_event(self, event: Event) -> int | None:
        """Store an event of a stored run and return its position.

        Return ``None`` when the id of the event is known. Raise
        ``NumberTakenError`` when another event of its agent has its number.
        """
        try:
            position: int | None = await self._connection.scalar(
                insert_or_skip(events)
                .values(
                    id=event.id,
                    run_id=event.run_id,
                    agent_id=event.agent_id,
                    turn=event.turn,
                    seq=event.seq,
                    time=event.time,
                    kind=event.kind,
                    data=event.data.model_dump(mode="json"),
                )
                .on_conflict_do_nothing(constraint="events_id")
                .returning(events.c.position)
            )
        except IntegrityError:
            # The run is there, and a known id is skipped.
            raise NumberTakenError(str(event.id)) from None
        return position

    async def runs(self) -> list[Run]:
        """Return every run, the newest first."""
        rows = await self._connection.execute(
            select(runs).order_by(runs.c.opened_at.desc(), runs.c.id)
        )
        return [_run(row) for row in rows]

    async def run(self, run_id: UUID) -> Run | None:
        rows = await self._connection.execute(select(runs).where(runs.c.id == run_id))
        row = rows.one_or_none()
        return None if row is None else _run(row)

    async def events(self, run_id: UUID, after: int, limit: int) -> list[StoredEvent]:
        """Return the events of a run after a position, in their order."""
        rows = await self._connection.execute(
            select(events)
            .where(events.c.run_id == run_id, events.c.position > after)
            .order_by(events.c.position)
            .limit(limit)
        )
        return [_stored_event(row) for row in rows]


def _run(row: Row[Any]) -> Run:
    return Run(
        id=row.id, task=row.task, state=RunState(row.state), opened_at=row.opened_at
    )


def _stored_event(row: Row[Any]) -> StoredEvent:
    message = {
        "id": str(row.id),
        "run_id": str(row.run_id),
        "agent_id": str(row.agent_id),
        "turn": row.turn,
        "seq": row.seq,
        "time": row.time.isoformat(),
        "kind": row.kind,
        "data": row.data,
    }
    return StoredEvent(row.position, event_from_bytes(json.dumps(message).encode()))
