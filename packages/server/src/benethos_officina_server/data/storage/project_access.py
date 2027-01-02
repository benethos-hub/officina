"""In which projects a user reads, and in which the user lets agents work.

Every query over several projects asks one of the two:

- A query that shows rows asks for the projects that the user reads, with
  ``in_readable``. That is ``Right.READ`` of ``domain/rights.py``, said in SQL.
- A query whose rows the server then acts on for the user asks for the projects in which
  the user lets agents work, with ``in_operable``. That is ``Right.OPERATE``.

The rules stand in ``readable_projects`` and ``operable_projects`` alone. So no query
holds a part of them. What they say of many projects, ``access_at`` in
``domain/rights.py`` says of one.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.tables.projects import (
    project_members,
    projects,
)
from benethos_officina_server.shared.places import projects_are_private


def readable_projects(by: UUID) -> Select[tuple[UUID]]:
    """Select the ids of the projects that a user reads."""
    return _projects_of(by, Access.READ, Access.WRITE)


def operable_projects(by: UUID) -> Select[tuple[UUID]]:
    """Select the ids of the projects in which a user lets agents work."""
    return _projects_of(by, Access.WRITE)


def _projects_of(by: UUID, *enough: Access) -> Select[tuple[UUID]]:
    """Select the projects of a user, and those to which one of these accesses leads."""
    every = select(projects.c.id)
    if not projects_are_private():
        return every
    given = select(project_members.c.project_id).where(
        project_members.c.user_id == by, project_members.c.access.in_(enough)
    )
    return every.where(or_(projects.c.owner_id == by, projects.c.id.in_(given)))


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


def in_operable(by: UUID, project_id: ColumnElement[Any]) -> ColumnElement[bool]:
    """Leave out what belongs to a project in which a user does not let agents work.

    A row without a project is about a chat and passes, as in ``in_readable``.
    """
    return or_(project_id.is_(None), project_id.in_(operable_projects(by)))
