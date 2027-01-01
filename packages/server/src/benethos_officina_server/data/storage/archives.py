"""Read how much the archives of the memory hold, and remove points from them."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Select,
    Subquery,
    and_,
    any_,
    delete,
    func,
    literal,
    not_,
    or_,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.states import (
    PointLevel,
    PointState,
    ThreadKind,
    ThreadState,
)
from benethos_officina_server.data.storage.run_states import UNFINISHED
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.memory import point_changes, points
from benethos_officina_server.data.storage.tables.results import thread_results
from benethos_officina_server.data.storage.tables.threads import (
    agents,
    runs,
    threads,
)
from benethos_officina_server.shared.agent_states import ENDED
from benethos_officina_server.shared.memory import PointInArchives
from benethos_officina_server.shared.results import ON_THEIR_WAY


class ArchiveTable:
    """The points below the entries of a project, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def every(self, project_id: UUID) -> list[PointInArchives]:
        """Return all points of a project, its entries included."""
        query = _sized(
            _at_rest().label("at_rest"),
            *by_key(points.c.state, points.c.made_from),
            project_id=project_id,
        )
        rows = await self._connection.execute(query.order_by(points.c.id))
        return [
            PointInArchives(
                id=row.id,
                level=PointLevel(row.level),
                kind=PointKind(row.kind),
                state=PointState(row.state),
                made_from=row.made_from,
                size=int(row.size),
                archived=bool(row.archived),
                at_rest=bool(row.at_rest),
            )
            for row in rows
        ]

    async def remove(self, numbers: Collection[int]) -> None:
        """Remove points and what was done with them. What refers to one stays."""
        # A list in the text of the query can be too long for it.
        every = literal(list(numbers), ARRAY(points.c.id.type))
        await self._connection.execute(delete(points).where(points.c.id == any_(every)))


def archive_sizes() -> Subquery:
    """Select how many bytes the archives of each project hold."""
    every = _sized().subquery()
    return (
        select(every.c.project_id, func.sum(every.c.size).label("archive_bytes"))
        .where(every.c.archived)
        .group_by(every.c.project_id)
        .subquery()
    )


def _sized(*more: ColumnElement[Any], project_id: UUID | None = None) -> Select[Any]:
    """Select points with their size and whether they lie in the archives.

    They are those of a project, or of all.
    """
    which: ColumnElement[bool] = true()
    of_which: ColumnElement[bool] = true()
    if project_id is not None:
        which = points.c.project_id == project_id
        of_which = point_changes.c.point_id.in_(select(points.c.id).where(which))
    of_changes = (
        select(point_changes.c.point_id, func.sum(point_changes.c.size).label("size"))
        .where(of_which)
        .group_by(point_changes.c.point_id)
        .subquery()
    )
    # Nearly every agent has ended, so those that have not are looked up.
    going_on = select(agents.c.id).where(agents.c.state.not_in(ENDED))
    # The memory of an agent is closed when it ends, and that of a thread with it.
    archived = or_(
        and_(points.c.level == PointLevel.AGENT, points.c.agent_id.not_in(going_on)),
        and_(
            points.c.level == PointLevel.THREAD, threads.c.state == ThreadState.CLOSED
        ),
        _is_old_note(),
    )
    return (
        select(
            points.c.id,
            points.c.project_id,
            points.c.level,
            points.c.kind,
            (points.c.size + func.coalesce(of_changes.c.size, 0)).label("size"),
            archived.label("archived"),
            *more,
        )
        .outerjoin(of_changes, of_changes.c.point_id == points.c.id)
        .outerjoin(threads, threads.c.id == points.c.thread_id)
        .where(which)
    )


def _is_old_note() -> ColumnElement[bool]:
    """Say whether a point is a note out of use. The console, its thread, stays open."""
    return and_(points.c.kind == PointKind.NOTE, points.c.state != PointState.IN_USE)


def _at_rest() -> ColumnElement[bool]:
    """Say whether nothing of the thread of a point goes on any more.

    Runs that wait in a closed thread still have their turn, and an agent can bring its
    result together with the branch that the threads start from or make a request to
    merge for it. What a clearing removes of such a thread is decided in
    ``domain/memory/clearing.py``.
    """
    unfinished = (
        select(runs.c.id)
        .where(runs.c.thread_id == threads.c.id)
        .where(runs.c.state.in_(UNFINISHED))
        .exists()
    )
    on_its_way = (
        select(thread_results.c.thread_id)
        .where(thread_results.c.thread_id == threads.c.id)
        .where(thread_results.c.state.in_(ON_THEIR_WAY))
        .exists()
    )
    closed = and_(
        threads.c.state == ThreadState.CLOSED,
        threads.c.kind == ThreadKind.WORK,
        not_(on_its_way),
        not_(unfinished),
    )
    return or_(closed, _is_old_note())
