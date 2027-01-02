"""Read the agents that are paused and wait for a person."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Row, Subquery, select, true
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.pauses import PauseReason
from benethos_officina_common.states import AgentState
from benethos_officina_server.data.storage.chat_access import writable_by
from benethos_officina_server.data.storage.project_access import in_operable
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import (
    agents,
    catalog_entries,
    runs,
    threads,
)
from benethos_officina_server.shared.waiting import PausedForPerson


class WaitingPauseTable:
    """The pauses that somebody has to end, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[PausedForPerson]:
        """Return those that a user may end, or those of a project, the oldest first."""
        every = every_waiting_pause(writable_by(by))
        query = select(every).where(in_operable(by, every.c.project_id))
        query = query.order_by(every.c.since, every.c.agent_id)
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        return [_paused(row) for row in await self._connection.execute(query)]

    async def of_project(self, project_id: UUID) -> list[tuple[UUID, PauseReason]]:
        """Return each thread of a project with a paused agent, and why it is paused.

        Those that go on by themselves are among them.
        """
        rows = await self._connection.execute(
            select(runs.c.thread_id, agents.c.pause_reason)
            .distinct()
            .join(runs, runs.c.id == agents.c.run_id)
            .join(threads, threads.c.id == runs.c.thread_id)
            .where(
                threads.c.project_id == project_id,
                agents.c.state == AgentState.PAUSED,
            )
            .order_by(runs.c.thread_id, agents.c.pause_reason)
        )
        return [(row.thread_id, row.pause_reason) for row in rows]

    async def with_reason(self, reason: PauseReason, *, by: UUID) -> list[UUID]:
        """Return the agents that are paused for a reason and on which a user decides.

        These are those of a chat in which the user writes, and of a project in which
        the user lets agents work.
        """
        rows = await self._connection.execute(
            select(agents.c.id)
            .join(runs, runs.c.id == agents.c.run_id)
            .join(threads, threads.c.id == runs.c.thread_id)
            .where(
                agents.c.state == AgentState.PAUSED,
                agents.c.pause_reason == reason,
                writable_by(by),
                in_operable(by, threads.c.project_id),
            )
            .order_by(agents.c.paused_at, agents.c.id)
        )
        return list(rows.scalars())


def every_waiting_pause(which: ColumnElement[bool] | None = None) -> Subquery:
    """Select the paused agents that do not go on by themselves, and the run of each.

    ``which`` is about their threads.
    """
    return (
        select(
            agents.c.id.label("agent_id"),
            catalog_entries.c.name.label("agent"),
            agents.c.pause_reason,
            agents.c.paused_at.label("since"),
            agents.c.run_id,
            runs.c.task,
            runs.c.place,
            runs.c.thread_id,
            threads.c.title.label("thread"),
            threads.c.project_id,
            projects.c.name.label("project"),
        )
        .select_from(agents)
        .join(catalog_entries, catalog_entries.c.id == agents.c.type_id)
        .join(runs, runs.c.id == agents.c.run_id)
        .join(threads, threads.c.id == runs.c.thread_id)
        .outerjoin(projects, projects.c.id == threads.c.project_id)
        .where(
            agents.c.state == AgentState.PAUSED,
            agents.c.goes_on_at.is_(None),
            true() if which is None else which,
        )
        .subquery()
    )


def _paused(row: Row[*tuple[Any, ...]]) -> PausedForPerson:
    return PausedForPerson(**row._mapping)
