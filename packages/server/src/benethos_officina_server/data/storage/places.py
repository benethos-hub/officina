"""Find the project or the chat that something belongs to."""

from __future__ import annotations

from typing import Any, Final
from uuid import UUID

from sqlalchemy import (
    BindParameter,
    Select,
    Uuid,
    and_,
    bindparam,
    case,
    func,
    null,
    select,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import ThreadKind
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.chats import private_to
from benethos_officina_server.data.storage.given_files import file_private_to
from benethos_officina_server.data.storage.tables.files import files
from benethos_officina_server.data.storage.tables.members import project_members
from benethos_officina_server.data.storage.tables.memory import points
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import agents, runs, threads
from benethos_officina_server.shared.places import Place, Thing

_ID: BindParameter[Any] = bindparam("id")
_BY: BindParameter[Any] = bindparam("by")
_OF_THREAD = select(threads.c.project_id, private_to().label("private_to"))
_OF_RUN = _OF_THREAD.join(runs, runs.c.thread_id == threads.c.id)


def _at(found: Select[*tuple[Any, ...]]) -> Select[*tuple[Any, ...]]:
    """Say of what was found who owns its place, and what the one who asks has there.

    It comes with its project, or with the user to whom it is private.
    """
    here = found.subquery()
    given = and_(
        project_members.c.place_id == here.c.project_id,
        project_members.c.user_id == _BY,
    )
    return (
        select(
            here.c.project_id,
            func.coalesce(here.c.private_to, projects.c.owner_id).label("owner_id"),
            project_members.c.access,
        )
        .select_from(here)
        .outerjoin(projects, projects.c.id == here.c.project_id)
        .outerjoin(project_members, given)
    )


_PLACES: Final[dict[Thing, Select[*tuple[Any, ...]]]] = {
    "project": _at(
        select(
            projects.c.id.label("project_id"), null().cast(Uuid).label("private_to")
        ).where(projects.c.id == _ID)
    ),
    # A chat is stored as a thread. For a request it is none.
    "thread": _at(
        _OF_THREAD.where(threads.c.id == _ID, threads.c.kind != ThreadKind.CHAT)
    ),
    "chat": _at(
        _OF_THREAD.where(threads.c.id == _ID, threads.c.kind == ThreadKind.CHAT)
    ),
    "run": _at(_OF_RUN.where(runs.c.id == _ID)),
    "agent": _at(
        _OF_RUN.join(agents, agents.c.run_id == runs.c.id).where(agents.c.id == _ID)
    ),
    # No agent of a chat has a memory today. Should one get it, what it marks is for the
    # user of the chat alone, and not for those of the project.
    "point": _at(
        select(
            case((private_to().is_(None), points.c.project_id)).label("project_id"),
            private_to().label("private_to"),
        )
        .select_from(points)
        .outerjoin(threads, threads.c.id == points.c.thread_id)
        .where(points.c.id == _ID)
    ),
    # A removed file is gone.
    "file": _at(
        select(files.c.project_id, file_private_to().label("private_to"))
        .outerjoin(threads, threads.c.id == files.c.chat_id)
        .where(files.c.id == _ID, files.c.removal.is_(None))
    ),
}


class PlaceTable:
    """The places of all that an id can stand for, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def of(self, thing: Thing, id_: UUID | int, *, by: UUID) -> Place | None:
        """Return where something belongs, or nothing when nothing has the id.

        ``by`` is the user who asks.
        """
        rows = await self._connection.execute(_PLACES[thing], {"id": id_, "by": by})
        row = rows.one_or_none()
        if row is None:
            return None
        access = None if row.access is None else Access(row.access)
        return Place(project_id=row.project_id, owner_id=row.owner_id, access=access)
