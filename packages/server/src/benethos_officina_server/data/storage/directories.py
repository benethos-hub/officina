"""Read and write the directories of the memory by subject."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import (
    PointChange,
    PointLevel,
    PointState,
    RunState,
)
from benethos_officina_server.data.storage.memory_tables import (
    directories,
    point_changes,
    points,
)
from benethos_officina_server.data.storage.tables import runs

_AT_WORK = (RunState.WAITING, RunState.OPENED, RunState.RUNNING)

# What is done with an offer, and what leaves the entry itself as it was.
_NO_NEWS = (
    PointChange.OFFERED,
    PointChange.ASKED,
    PointChange.ORIGINAL_REMOVED,
)


@dataclass(frozen=True)
class NewsOfEntries:
    """What changed in the entries of a project after a change."""

    # The number of the newest change.
    newest: int
    # Whether one of the changes was made by a person or by a run that has ended.
    settled: bool


class DirectoryTable:
    """The directories by subject, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def asked_to(self, project_id: UUID) -> int:
        """Return up to which change a run was told of the entries, or 0."""
        found: int | None = await self._connection.scalar(
            select(directories.c.asked_to).where(directories.c.project_id == project_id)
        )
        return found or 0

    async def ask(self, project_id: UUID, up_to: int) -> None:
        """Keep up to which change a run is told of the entries."""
        await self._connection.execute(
            insert(directories)
            .values(project_id=project_id, asked_to=up_to)
            .on_conflict_do_update(
                index_elements=[directories.c.project_id], set_={"asked_to": up_to}
            )
        )

    async def news(self, project_id: UUID, after: int) -> NewsOfEntries | None:
        """Return what changed in the entries in use after a change, if anything.

        An entry that went out of use counts, and an offer does not.
        """
        in_use = PointState.IN_USE
        rows = await self._connection.execute(
            select(
                func.max(point_changes.c.position).label("newest"),
                func.bool_or(
                    or_(runs.c.id.is_(None), runs.c.state.not_in(_AT_WORK))
                ).label("settled"),
            )
            .join(points, points.c.id == point_changes.c.point_id)
            .outerjoin(runs, runs.c.id == point_changes.c.run_id)
            .where(points.c.project_id == project_id)
            .where(points.c.level == PointLevel.PROJECT)
            .where(point_changes.c.position > after)
            .where(point_changes.c.what.not_in(_NO_NEWS))
            .where(
                or_(
                    points.c.state == in_use,
                    point_changes.c.before["state"].astext == in_use,
                )
            )
        )
        row = rows.one()
        return None if row.newest is None else NewsOfEntries(row.newest, row.settled)
