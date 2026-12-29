"""Read and write the projects."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any
from uuid import UUID

from sqlalchemy import Row, select, update
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.ext.asyncio import AsyncConnection

from agent_xt_server.data.storage.tables import projects
from agent_xt_server.shared.records import NewProject, Project


class ProjectTable:
    """The projects, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, project: NewProject) -> bool:
        """Store a project. Return ``False`` when its name is taken."""
        added = await self._connection.scalar(
            insert_or_skip(projects)
            .values(asdict(project))
            .on_conflict_do_nothing(constraint="projects_name")
            .returning(projects.c.id)
        )
        return added is not None

    async def every(self) -> list[Project]:
        """Return every project in the order of the names."""
        rows = await self._connection.execute(select(projects).order_by("name"))
        return [_project(row) for row in rows]

    async def one(self, project_id: UUID) -> Project | None:
        rows = await self._connection.execute(
            select(projects).where(projects.c.id == project_id)
        )
        row = rows.one_or_none()
        return None if row is None else _project(row)

    async def change(self, project_id: UUID, fields: dict[str, Any]) -> None:
        await self._connection.execute(
            update(projects).where(projects.c.id == project_id).values(fields)
        )


def _project(row: Row[*tuple[Any, ...]]) -> Project:
    return Project(**row._mapping)
