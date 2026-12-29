"""Read and write what the runs of a console leave for the later ones."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Row, and_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from agent_xt_common.states import Author, RunState
from agent_xt_server.data.storage.tables import agents, events, runs
from agent_xt_server.shared.records import Failure, RunOfConsole

# The runs that began, each with the event that ended it, if there is one.
_RUNS = (
    select(
        runs.c.place,
        runs.c.task,
        runs.c.state,
        runs.c.entered_by,
        runs.c.summary,
        events.c.kind,
        events.c.data,
    )
    .join(agents, and_(agents.c.run_id == runs.c.id, agents.c.parent_id.is_(None)))
    .outerjoin(
        events,
        and_(
            # The run is named for the index.
            events.c.run_id == runs.c.id,
            events.c.agent_id == agents.c.id,
            events.c.kind.in_(("agent_finished", "agent_failed")),
        ),
    )
    .where(agents.c.turn > 0)
)


class ConversationTable:
    """The runs of the consoles as later runs see them, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def before(self, console: UUID, place: int) -> list[RunOfConsole]:
        """Return the runs before a place, in the order of the line."""
        rows = await self._connection.execute(
            _RUNS.where(runs.c.thread_id == console, runs.c.place < place).order_by(
                runs.c.place
            )
        )
        return [_run(row) for row in rows]

    async def summarize(self, run_id: UUID, summary: str) -> None:
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(summary=summary)
        )


def _run(row: Row[*tuple[Any, ...]]) -> RunOfConsole:
    data = row.data or {}
    failed = row.kind == "agent_failed"
    return RunOfConsole(
        place=row.place,
        task=row.task,
        state=RunState(row.state),
        entered_by=Author(row.entered_by),
        summary=row.summary,
        answer=data["result"]["text"] if row.kind == "agent_finished" else None,
        failure=Failure(data["error"], data["message"]["text"]) if failed else None,
    )
