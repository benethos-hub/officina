"""Read the results on which a person decides.

The coordinator checked one, and the person confirms it. Or somebody took one, and it
did not arrive.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Row,
    Subquery,
    and_,
    case,
    exists,
    not_,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.states import (
    ResultReason,
    ResultState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.outside import left_work
from benethos_officina_server.data.storage.project_access import in_operable
from benethos_officina_server.data.storage.projects import (
    moves_start,
    server_for_requests,
)
from benethos_officina_server.data.storage.results import OF_NOW
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.results import thread_results
from benethos_officina_server.data.storage.tables.threads import threads
from benethos_officina_server.shared.waiting import TO_CONFIRM, WaitingResult

# What became of a taken result that is not where it was to go.
_NOT_THERE = (
    ResultState.BESIDE,
    ResultState.IN_USE,
    ResultState.FAILED,
    ResultState.NOT_REQUESTED,
)


class WaitingResultTable:
    """The results on which a person decides, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(
        self, project_id: UUID | None = None, *, by: UUID
    ) -> list[WaitingResult]:
        """Return those on which a user decides, or those of a project.

        The oldest one comes first.
        """
        every = every_waiting_result()
        query = select(every).where(in_operable(by, every.c.project_id))
        query = query.order_by(every.c.since, every.c.thread_id)
        if project_id is not None:
            query = query.where(every.c.project_id == project_id)
        return [_waiting(row) for row in await self._connection.execute(query)]

    async def did_not_arrive(self, thread_id: UUID) -> bool:
        """Say whether that of a thread is one that somebody took."""
        every = every_waiting_result()
        taken = every.c.result_state != TO_CONFIRM
        found = select(exists().where(every.c.thread_id == thread_id, taken))
        return bool(await self._connection.scalar(found))


def waits_for_person() -> ColumnElement[bool]:
    """Say whether a person decides on the result of a thread.

    Its project is in the query too, and so is its result, if it has one.
    """
    return or_(is_to_confirm(), did_not_arrive())


def is_to_confirm() -> ColumnElement[bool]:
    """Say whether the coordinator checked the result, and nobody decided yet."""
    return and_(
        threads.c.kind == ThreadKind.WORK,
        threads.c.state == ThreadState.OPEN,
        threads.c.checked_at.is_not(None),
        projects.c.archived_at.is_(None),
    )


def did_not_arrive() -> ColumnElement[bool]:
    """Say whether somebody took the result and it is not where it was to go.

    The thread is closed. One that is open again gets a new result. A project in the
    archive takes no result, and one that wants results nowhere misses none. Where the
    Git server had a request already, nothing is left to do.
    """
    return and_(
        threads.c.kind == ThreadKind.WORK,
        threads.c.state == ThreadState.CLOSED,
        thread_results.c.state.in_(_NOT_THERE),
        thread_results.c.reason.is_distinct_from(ResultReason.MADE_BEFORE),
        projects.c.archived_at.is_(None),
        _goes_somewhere(),
    )


def _goes_somewhere() -> ColumnElement[bool]:
    """Say whether a project wants the work of a taken result anywhere."""
    return or_(moves_start(), server_for_requests().is_not(None))


def every_waiting_result() -> Subquery:
    """Select the results that wait, each with its thread and its project."""
    checked = is_to_confirm()
    # An open thread can have a result that stayed out. That is over when it is checked.
    missing = not_(checked)
    return (
        select(
            threads.c.id.label("thread_id"),
            threads.c.title.label("thread"),
            threads.c.project_id,
            projects.c.name.label("project"),
            case((missing, thread_results.c.state), else_=TO_CONFIRM).label(
                "result_state"
            ),
            case((missing, thread_results.c.reason)).label("reason"),
            case((missing, thread_results.c.said)).label("said"),
            threads.c.checked_in.label("checked_in"),
            or_(missing, and_(left_work(), _goes_somewhere())).label("moves_work"),
            server_for_requests().label("git_server"),
            case(
                (missing, thread_results.c.asked_at), else_=threads.c.checked_at
            ).label("since"),
        )
        .outerjoin(thread_results, OF_NOW)
        .join(projects, projects.c.id == threads.c.project_id)
        .where(waits_for_person())
        .subquery()
    )


def _waiting(row: Row[*tuple[Any, ...]]) -> WaitingResult:
    fields = dict(row._mapping)
    if row.result_state != TO_CONFIRM:
        fields["result_state"] = ResultState(row.result_state)
    fields["reason"] = None if row.reason is None else ResultReason(row.reason)
    fields["git_server"] = None if row.git_server is None else GitServer(row.git_server)
    return WaitingResult(**fields)
