"""Which projects a user reads. Every list over several projects asks it here.

It says in SQL what ``Right.READ`` in ``domain/rights.py`` says for one place. The rule
stands in ``readable_projects`` alone. So no query holds a part of it. Every user reads
every project so far.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.tables.projects import projects


def readable_projects(by: UUID) -> Select[tuple[UUID]]:
    """Select the ids of the projects that a user reads."""
    return select(projects.c.id)


def in_readable(by: UUID, project_id: ColumnElement[Any]) -> ColumnElement[bool]:
    """Leave out what belongs to a project that a user does not read.

    ``project_id`` is the column with the id of that project. A row without one is about
    a chat and passes. Who sees a chat is said by ``seen_by``.
    """
    return or_(project_id.is_(None), project_id.in_(readable_projects(by)))


async def is_readable(connection: AsyncConnection, by: UUID, project_id: UUID) -> bool:
    """Say whether a user reads one project."""
    found = readable_projects(by).where(projects.c.id == project_id)
    return bool(await connection.scalar(select(exists(found))))
