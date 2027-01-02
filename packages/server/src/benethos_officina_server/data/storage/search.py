"""Search the projects by name and description, the threads and chats by title."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import ThreadKind, ThreadState
from benethos_officina_server.data.storage.chat_access import seen_by
from benethos_officina_server.data.storage.project_access import in_readable
from benethos_officina_server.data.storage.projects import PROJECTS, project_of
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import threads
from benethos_officina_server.shared.chats import ChatHit
from benethos_officina_server.shared.projects import Project, ThreadHit

# What belongs to a project in the archive comes last.
_ARCHIVED = projects.c.archived_at.is_not(None)


class SearchTable:
    """What holds a text. Small and large letters are the same."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def projects(self, text: str, most: int, by: UUID) -> list[Project]:
        """Return at most so many projects that a user reads, in the order of names."""
        fields = (projects.c.name, projects.c.description)
        rows = await self._connection.execute(
            PROJECTS.where(
                or_(*(one.icontains(text, autoescape=True) for one in fields)),
                in_readable(by, projects.c.id),
            )
            .order_by(_ARCHIVED, projects.c.name, projects.c.created_at)
            .limit(most)
        )
        return [project_of(row) for row in rows]

    async def threads(self, text: str, most: int, by: UUID) -> list[ThreadHit]:
        """Return at most so many threads for work, the one opened last first.

        They are those of the projects that a user reads.
        """
        rows = await self._connection.execute(
            select(
                threads.c.id,
                threads.c.title,
                threads.c.state,
                threads.c.project_id,
                projects.c.name.label("project"),
                _ARCHIVED.label("archived"),
            )
            .join(projects, projects.c.id == threads.c.project_id)
            .where(threads.c.kind == ThreadKind.WORK)
            .where(in_readable(by, threads.c.project_id))
            .where(threads.c.title.icontains(text, autoescape=True))
            .order_by(_ARCHIVED, threads.c.opened_at.desc(), threads.c.id)
            .limit(most)
        )
        return [
            ThreadHit(**{**row._mapping, "state": ThreadState(row.state)})
            for row in rows
        ]

    async def chats(self, text: str, most: int, by: UUID) -> list[ChatHit]:
        """Return at most so many chats that a user sees, the one opened last first."""
        rows = await self._connection.execute(
            select(threads.c.id, threads.c.title)
            .where(threads.c.kind == ThreadKind.CHAT, seen_by(by))
            .where(threads.c.title.icontains(text, autoescape=True))
            .order_by(threads.c.opened_at.desc(), threads.c.id)
            .limit(most)
        )
        return [ChatHit(**row._mapping) for row in rows]
