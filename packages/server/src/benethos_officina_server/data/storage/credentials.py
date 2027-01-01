"""Read and write the sealed credentials of the projects."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as insert_or_change
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.tables.projects import project_credentials


class CredentialTable:
    """The credential of each project, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def keep(self, project_id: UUID, sealed: bytes, by: UUID) -> None:
        """Store the credential of a project in place of the one before."""
        row = insert_or_change(project_credentials).values(
            project_id=project_id, sealed=sealed, set_by_user_id=by
        )
        await self._connection.execute(
            row.on_conflict_do_update(
                index_elements=["project_id"],
                set_={
                    "sealed": row.excluded.sealed,
                    "set_by_user_id": row.excluded.set_by_user_id,
                },
            )
        )

    async def of_project(self, project_id: UUID) -> bytes | None:
        found: bytes | None = await self._connection.scalar(
            select(project_credentials.c.sealed).where(
                project_credentials.c.project_id == project_id
            )
        )
        return found

    async def remove(self, project_id: UUID) -> bool:
        """Remove the credential of a project. Return ``False`` when it has none."""
        removed = await self._connection.scalar(
            delete(project_credentials)
            .where(project_credentials.c.project_id == project_id)
            .returning(project_credentials.c.project_id)
        )
        return removed is not None
