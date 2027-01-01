"""Read and write the directories of the memory by subject."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from uuid import UUID

from sqlalchemy import ColumnElement, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import (
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.run_states import UNFINISHED
from benethos_officina_server.data.storage.tables.memory import (
    memory_directories,
    point_changes,
    points,
)
from benethos_officina_server.data.storage.tables.threads import runs
from benethos_officina_server.shared.memory import SubjectOfMemory, WrittenDirectory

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
            select(memory_directories.c.asked_to).where(
                memory_directories.c.project_id == project_id
            )
        )
        return found or 0

    async def ask(self, project_id: UUID, up_to: int) -> None:
        """Keep up to which change a run is told of the entries."""
        await self._connection.execute(
            insert(memory_directories)
            .values(project_id=project_id, asked_to=up_to)
            .on_conflict_do_update(
                index_elements=[memory_directories.c.project_id],
                set_={"asked_to": up_to},
            )
        )

    async def news(self, project_id: UUID, after: int) -> NewsOfEntries | None:
        """Return what changed in the entries in use after a change, if anything.

        An entry that went out of use counts, and an offer does not.
        """
        rows = await self._connection.execute(
            select(
                func.max(point_changes.c.position).label("newest"),
                func.bool_or(
                    or_(runs.c.id.is_(None), runs.c.state.not_in(UNFINISHED))
                ).label("settled"),
            )
            .join(points, points.c.id == point_changes.c.point_id)
            .outerjoin(runs, runs.c.id == point_changes.c.run_id)
            .where(*_in_the_entries(project_id, after))
        )
        row = rows.one()
        return None if row.newest is None else NewsOfEntries(row.newest, row.settled)

    async def changed(self, project_id: UUID, after: int) -> set[int]:
        """Return the numbers of the entries that came or changed after a change."""
        rows = await self._connection.scalars(
            select(points.c.id)
            .distinct()
            .join(point_changes, points.c.id == point_changes.c.point_id)
            .where(*_in_the_entries(project_id, after))
        )
        return set(rows)

    async def write(
        self,
        project_id: UUID,
        run_id: UUID,
        text: str,
        subjects: Sequence[SubjectOfMemory],
    ) -> None:
        """Keep what a run wrote. It reaches to the change that the run was told of."""
        await self._connection.execute(
            update(memory_directories)
            .where(memory_directories.c.project_id == project_id)
            .values(
                text=text,
                subjects=[asdict(one) for one in subjects],
                reaches_to=memory_directories.c.asked_to,
                run_id=run_id,
                written_at=func.clock_timestamp(),
            )
        )

    async def written(self, project_id: UUID) -> WrittenDirectory | None:
        """Return the directory by subject that was written last, if one counts.

        It counts no more once an entry was blocked that its writer was told of. The
        words of the entry can stand in the sentence of a subject.
        """
        blocked = (
            select(point_changes.c.position)
            .join(points, points.c.id == point_changes.c.point_id)
            .where(
                points.c.project_id == memory_directories.c.project_id,
                points.c.level == PointLevel.PROJECT,
                point_changes.c.position > memory_directories.c.reaches_to,
                point_changes.c.what == PointChange.BLOCKED,
                point_changes.c.before["state"].astext == PointState.IN_USE,
            )
        )
        rows = await self._connection.execute(
            select(memory_directories)
            .where(memory_directories.c.project_id == project_id)
            .where(memory_directories.c.text.is_not(None))
            .where(~exists(blocked))
        )
        row = rows.one_or_none()
        if row is None:
            return None
        return WrittenDirectory(
            text=row.text,
            subjects=tuple(
                SubjectOfMemory(**one | {"entries": tuple(one["entries"])})
                for one in row.subjects
            ),
            reaches_to=row.reaches_to,
            run_id=row.run_id,
            written_at=row.written_at,
        )


def _in_the_entries(project_id: UUID, after: int) -> list[ColumnElement[bool]]:
    """Return what a change of an entry of a project has to be."""
    in_use = PointState.IN_USE
    return [
        points.c.project_id == project_id,
        points.c.level == PointLevel.PROJECT,
        point_changes.c.position > after,
        point_changes.c.what.not_in(_NO_NEWS),
        or_(
            points.c.state == in_use,
            point_changes.c.before["state"].astext == in_use,
        ),
    ]
