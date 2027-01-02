"""In which projects a user reads, lets agents work, and is the owner.

Every query over several projects asks one of the three. Each is a right of
``domain/rights.py``, said in SQL:

- A query that shows rows asks for the projects that the user reads, with
  ``in_readable``. That is ``Right.READ``.
- A query for what the user or the server then acts on asks for the projects in which
  the user lets agents work, with ``in_operable``. That is ``Right.OPERATE``.
- A query for what the owner alone decides on asks for what is the user's own, with
  ``in_owned``. That is ``Right.OWN``. It can ask about a chat too.

The rules for projects stand in ``readable_projects``, ``operable_projects`` and
``owned_projects`` alone. So no query holds a part of them. What they say of many
projects, ``access_at`` in ``domain/rights.py`` says of one.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.members import shared_with
from benethos_officina_server.data.storage.tables.members import project_members
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.shared.places import projects_are_private


def readable_projects(by: UUID) -> Select[tuple[UUID]]:
    """Select the ids of the projects that a user reads."""
    return _own_and(by, shared_with(project_members, by))


def operable_projects(by: UUID) -> Select[tuple[UUID]]:
    """Select the ids of the projects in which a user lets agents work."""
    return _own_and(by, shared_with(project_members, by, to_write=True))


def owned_projects(by: UUID) -> Select[tuple[UUID]]:
    """Select the ids of the projects in which a user has the rights of the owner."""
    return _own_and(by)


def _own_and(by: UUID, *shared: Select[tuple[UUID]]) -> Select[tuple[UUID]]:
    """Select the projects of a user and the shared ones, or all while all are open."""
    every = select(projects.c.id)
    if not projects_are_private():
        return every
    given = (projects.c.id.in_(one) for one in shared)
    return every.where(or_(projects.c.owner_id == by, *given))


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


def in_owned(
    by: UUID,
    project_id: ColumnElement[Any],
    opened_by: ColumnElement[Any] | None = None,
) -> ColumnElement[bool]:
    """Leave out what belongs to a project or a chat of somebody else.

    A row without a project is about a chat. Its owner is the user who began it, and
    ``opened_by`` is the column with that user. Without it a row of a chat is left out.
    """
    owned = project_id.in_(owned_projects(by))
    if opened_by is None:
        return owned
    return or_(owned, and_(project_id.is_(None), opened_by == by))
