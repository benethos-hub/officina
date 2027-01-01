"""Read the results that wait for a person, since they did not arrive."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Row, Subquery, and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.states import (
    ResultReason,
    ResultState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.projects import (
    moves_start,
    server_for_requests,
)
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import thread_results, threads
from benethos_officina_server.shared.waiting import WaitingResult

# What became of a taken result that is not where it was to go.
_NOT_THERE = (
    ResultState.BESIDE,
    ResultState.IN_USE,
    ResultState.FAILED,
    ResultState.NOT_REQUESTED,
)


class WaitingResultTable:
    """The results that did not arrive, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(self, project_id: UUID | None = None) -> list[WaitingResult]:
        """Return all of them or those of a project. The oldest one comes first."""
        every = every_waiting_result()
        query = select(every).order_by(every.c.since, every.c.thread_id)
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        return [_waiting(row) for row in await self._connection.execute(query)]

    async def has(self, thread_id: UUID) -> bool:
        """Say whether the result of a thread is one of them."""
        every = every_waiting_result()
        found = select(exists().where(every.c.thread_id == thread_id))
        return bool(await self._connection.scalar(found))


def did_not_arrive() -> ColumnElement[bool]:
    """Say whether the result of a thread waits. Its project is in the query too.

    The thread is closed. One that is open again has a next task. A project in the
    archive takes no result, and one that wants results nowhere misses none. Where the
    Git server had a request already, nothing is left to do.
    """
    return and_(
        threads.c.kind == ThreadKind.WORK,
        threads.c.state == ThreadState.CLOSED,
        thread_results.c.state.in_(_NOT_THERE),
        thread_results.c.reason.is_distinct_from(ResultReason.MADE_BEFORE),
        projects.c.archived_at.is_(None),
        or_(moves_start(), server_for_requests().is_not(None)),
    )


def every_waiting_result() -> Subquery:
    """Select the results that wait, each with its thread and its project."""
    return (
        select(
            threads.c.id.label("thread_id"),
            threads.c.title.label("thread"),
            threads.c.project_id,
            projects.c.name.label("project"),
            thread_results.c.state.label("result_state"),
            thread_results.c.reason,
            thread_results.c.said,
            server_for_requests().label("git_server"),
            thread_results.c.asked_at.label("since"),
        )
        .join(thread_results, thread_results.c.thread_id == threads.c.id)
        .join(projects, projects.c.id == threads.c.project_id)
        .where(did_not_arrive())
        .subquery()
    )


def _waiting(row: Row[*tuple[Any, ...]]) -> WaitingResult:
    fields = dict(row._mapping)
    fields["result_state"] = ResultState(row.result_state)
    fields["reason"] = None if row.reason is None else ResultReason(row.reason)
    fields["git_server"] = None if row.git_server is None else GitServer(row.git_server)
    return WaitingResult(**fields)
