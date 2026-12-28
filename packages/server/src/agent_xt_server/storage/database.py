"""Read and write the runs and their events."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Row, insert, select, update
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from agent_xt_common.events import Event, event_from_bytes
from agent_xt_server.runs import (
    Run,
    RunState,
    SeqTakenError,
    StoredEvent,
    UnknownRunError,
    state_after,
)
from agent_xt_server.storage.address import with_driver
from agent_xt_server.storage.tables import events, runs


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

    async def open_run(self, task: str) -> UUID:
        """Store a new run and return its id."""
        run_id = uuid4()
        async with self._engine.begin() as connection:
            await connection.execute(
                insert(runs).values(id=run_id, task=task, state=RunState.OPENED)
            )
        return run_id

    async def add_event(self, event: Event) -> int | None:
        """Store an event, set the state of its run and return its position.

        Return ``None`` when the id of the event is known. Then nothing is
        written.
        """
        async with self._engine.begin() as connection:
            # The lock lets the events of one run in one after another. A
            # reader that saw a position never misses a lower one.
            state = await connection.scalar(
                select(runs.c.state).where(runs.c.id == event.run_id).with_for_update()
            )
            if state is None:
                raise UnknownRunError(str(event.run_id))
            try:
                position: int | None = await connection.scalar(
                    insert_or_skip(events)
                    .values(
                        id=event.id,
                        run_id=event.run_id,
                        agent_id=event.agent_id,
                        seq=event.seq,
                        time=event.time,
                        kind=event.kind,
                        data=event.data.model_dump(mode="json"),
                    )
                    .on_conflict_do_nothing(constraint="events_id")
                    .returning(events.c.position)
                )
            except IntegrityError:
                # The run is locked and there, and a known id is skipped.
                raise SeqTakenError(str(event.id)) from None
            if position is None:
                return None
            following = state_after(RunState(state), event.kind)
            if following != state:
                await connection.execute(
                    update(runs)
                    .where(runs.c.id == event.run_id)
                    .values(state=following)
                )
            return position

    async def runs(self) -> list[Run]:
        """Return every run, the newest first."""
        async with self._engine.connect() as connection:
            rows = await connection.execute(
                select(runs).order_by(runs.c.opened_at.desc(), runs.c.id)
            )
            return [_run(row) for row in rows]

    async def run(self, run_id: UUID) -> Run:
        """Return one run or raise ``UnknownRunError``."""
        async with self._engine.connect() as connection:
            row = (
                await connection.execute(select(runs).where(runs.c.id == run_id))
            ).one_or_none()
        if row is None:
            raise UnknownRunError(str(run_id))
        return _run(row)

    async def events(self, run_id: UUID, after: int, limit: int) -> list[StoredEvent]:
        """Return the events of a run after a position, in their order."""
        async with self._engine.connect() as connection:
            rows = await connection.execute(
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
        "seq": row.seq,
        "time": row.time.isoformat(),
        "kind": row.kind,
        "data": row.data,
    }
    return StoredEvent(row.position, event_from_bytes(json.dumps(message).encode()))
