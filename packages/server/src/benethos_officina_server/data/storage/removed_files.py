"""Read removed files of the projects, bring them back and delete them."""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.files import file_removals, files
from benethos_officina_server.shared.files import RemovedFile


class RemovedFileTable:
    """The files that were removed and are kept, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def of_project(
        self, project_id: UUID, kept_for: timedelta
    ) -> list[RemovedFile]:
        """Return the removed files of a project, the one removed last first."""
        other = files.alias()
        is_taken = (
            select(other.c.id)
            .where(other.c.project_id == files.c.project_id)
            .where(other.c.name == files.c.name)
            .where(other.c.version.is_not(None), other.c.removal.is_(None))
            .exists()
        )
        # Of the versions that went together the newest one stands for the file.
        rows = await self._connection.execute(
            select(
                file_removals.c.id,
                files.c.name,
                files.c.belongs_to,
                files.c.size,
                func.count().over(partition_by=files.c.removal).label("versions"),
                file_removals.c.removed_at,
                file_removals.c.removed_by,
                named(file_removals.c.removed_by_user_id, "removed_by_user"),
                is_taken.label("name_taken"),
            )
            .select_from(file_removals)
            .join(files, files.c.removal == file_removals.c.id)
            .where(file_removals.c.project_id == project_id)
            .where(file_removals.c.removed_at > func.now() - kept_for)
            .ext(distinct_on(file_removals.c.id))
            .order_by(file_removals.c.id, files.c.version.desc())
        )
        found = [
            RemovedFile(
                **{
                    **row._mapping,
                    "belongs_to": FileSide(row.belongs_to),
                    "removed_by": Author(row.removed_by),
                    "removed_by_user": user_in(row.removed_by_user),
                }
            )
            for row in rows
        ]
        return sorted(found, key=lambda one: (one.removed_at, one.id), reverse=True)

    async def lock(self, removal: UUID) -> bool:
        """Hold back others that change a removal. Say whether it is there."""
        query = select(file_removals.c.id).where(file_removals.c.id == removal)
        return await self._connection.scalar(query.with_for_update()) is not None

    async def bring_back(self, removal: UUID, name: str) -> None:
        """Make the versions that went together files again, under a name."""
        await self._connection.execute(
            update(files)
            .where(files.c.removal == removal)
            .values(removal=None, name=name)
        )
        await self._delete(file_removals.c.id == removal)

    async def delete(self, removal: UUID) -> None:
        """Delete the versions that went together, with their content."""
        await self._delete(file_removals.c.id == removal)

    async def delete_older(self, than: timedelta) -> None:
        """Delete in every project what was removed so long ago."""
        await self._delete(file_removals.c.removed_at <= func.now() - than)

    async def _delete(self, which: ColumnElement[bool]) -> None:
        """Delete removals. The versions that still belong to one go with it."""
        await self._connection.execute(delete(file_removals).where(which))
