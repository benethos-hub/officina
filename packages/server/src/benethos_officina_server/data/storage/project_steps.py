"""Read and write what persons did with the projects themselves."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import ProjectAct
from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.projects import project_changes
from benethos_officina_server.shared.project_steps import ProjectStep


class ProjectStepTable:
    """The steps, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(
        self,
        project_id: UUID,
        what: ProjectAct,
        by: UUID,
        *about: str,
        about_user: UUID | None = None,
    ) -> None:
        """Keep that a person did something, and the names of what it was done with.

        ``about_user`` is the one who got the project, or whose access it is about.
        """
        await self._connection.execute(
            insert(project_changes).values(
                project_id=project_id,
                what=what,
                by_user_id=by,
                about=list(about),
                about_user_id=about_user,
            )
        )

    async def some(
        self, project_id: UUID, after: int | None, most: int
    ) -> list[ProjectStep]:
        """Return at most so many steps of a project, the newest first.

        With ``after`` they are those that are older than the step with this number.
        """
        table = project_changes.c
        query = (
            select(
                *by_key(table.number, table.time, table.what, table.about),
                named(table.by_user_id, "by_user"),
                named(table.about_user_id, "about_user"),
            )
            .where(table.project_id == project_id)
            .order_by(table.number.desc())
            .limit(most)
        )
        if after is not None:
            query = query.where(table.number < after)
        rows = await self._connection.execute(query)
        return [
            ProjectStep(
                number=row.number,
                time=row.time,
                what=ProjectAct(row.what),
                about=tuple(row.about),
                by_user=user_in(row.by_user),
                about_user=user_in(row.about_user),
            )
            for row in rows
        ]

    async def changed_since(
        self, project_id: UUID, time: datetime, *fields: str
    ) -> bool:
        """Say whether one of these fields of a project got another value since then."""
        table = project_changes.c
        found = await self._connection.scalar(
            select(table.number)
            .where(table.project_id == project_id)
            .where(table.what == ProjectAct.CHANGED)
            .where(table.about.overlap(fields))
            .where(table.time > time)
            .limit(1)
        )
        return found is not None

    async def count(self, project_id: UUID) -> int:
        found: int | None = await self._connection.scalar(
            select(func.count())
            .select_from(project_changes)
            .where(project_changes.c.project_id == project_id)
        )
        return found or 0
