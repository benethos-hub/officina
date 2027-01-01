"""Read and write what the runs of a console leave for the later ones."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Row, and_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import Author, RunState
from benethos_officina_server.data.storage.tables.threads import agents, events, runs
from benethos_officina_server.shared.chats import UsedTool
from benethos_officina_server.shared.records import Failure, Fold, RunOfConsole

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
    .where(agents.c.turn > 0, runs.c.folds_to.is_(None))
)


class ConversationTable:
    """The runs of the consoles as later runs see them, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def between(
        self, console: UUID, after: int, before: int
    ) -> list[RunOfConsole]:
        """Return the runs between two places, in the order of the line.

        A run that folds is none of them.
        """
        rows = await self._connection.execute(
            _RUNS.where(runs.c.thread_id == console)
            .where(runs.c.place > after, runs.c.place < before)
            .order_by(runs.c.place)
        )
        return [_run(row) for row in rows]

    async def newest_answered(self, console: UUID, before: int) -> RunOfConsole | None:
        """Return the newest run before a place that ended with an answer."""
        rows = await self._connection.execute(
            _RUNS.where(runs.c.thread_id == console, runs.c.place < before)
            .where(events.c.kind == "agent_finished")
            .order_by(runs.c.place.desc())
            .limit(1)
        )
        row = rows.one_or_none()
        return None if row is None else _run(row)

    async def used_tools(
        self, console: UUID, after: int, before: int
    ) -> dict[int, list[UsedTool]]:
        """Return the calls that succeeded in the runs between two places, in order.

        They stand by the place of their run.
        """
        data = events.c.data
        rows = await self._connection.execute(
            select(
                runs.c.place,
                events.c.agent_id,
                events.c.kind,
                data["call_id"].astext.label("call_id"),
                data["tool"].astext.label("tool"),
                data["arguments"]["text"].astext.label("arguments"),
                data["succeeded"].as_boolean().label("succeeded"),
            )
            .join(events, events.c.run_id == runs.c.id)
            .where(runs.c.thread_id == console)
            .where(runs.c.place > after, runs.c.place < before)
            .where(events.c.kind.in_(("tool_called", "tool_returned")))
            .order_by(runs.c.place, events.c.position)
        )
        used: dict[int, list[UsedTool]] = {}
        arguments: dict[tuple[UUID, str], str] = {}
        for row in rows:
            call = (row.agent_id, row.call_id)
            if row.kind == "tool_called":
                arguments[call] = row.arguments
            elif row.succeeded:
                one = UsedTool(row.tool, arguments.get(call, ""))
                used.setdefault(row.place, []).append(one)
        return used

    async def newest_fold(self, console: UUID, before: int) -> Fold | None:
        """Return what the newest run before a place wrote that folded."""
        rows = await self._connection.execute(
            select(runs.c.folds_to, runs.c.conversation)
            .where(runs.c.thread_id == console, runs.c.place < before)
            # One that failed or was stopped can have written it before.
            .where(runs.c.conversation.is_not(None), runs.c.state == RunState.FINISHED)
            .order_by(runs.c.place.desc())
            .limit(1)
        )
        row = rows.one_or_none()
        return None if row is None else Fold(row.folds_to, row.conversation)

    async def summarize(self, run_id: UUID, summary: str) -> None:
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(summary=summary)
        )

    async def fold(self, run_id: UUID, conversation: str) -> None:
        await self._connection.execute(
            update(runs).where(runs.c.id == run_id).values(conversation=conversation)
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
