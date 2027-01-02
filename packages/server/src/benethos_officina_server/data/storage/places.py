"""Find the project or the chat that something belongs to."""

from __future__ import annotations

from typing import Any, Final
from uuid import UUID

from sqlalchemy import BindParameter, Select, bindparam, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.states import ThreadKind
from benethos_officina_server.data.storage.chats import private_to
from benethos_officina_server.data.storage.given_files import file_private_to
from benethos_officina_server.data.storage.tables.files import files
from benethos_officina_server.data.storage.tables.memory import points
from benethos_officina_server.data.storage.tables.projects import projects
from benethos_officina_server.data.storage.tables.threads import agents, runs, threads
from benethos_officina_server.shared.places import Place, Thing

_ID: BindParameter[Any] = bindparam("id")
_OF_THREAD = select(threads.c.project_id, private_to().label("owner_id"))
_OF_RUN = _OF_THREAD.join(runs, runs.c.thread_id == threads.c.id)

_PLACES: Final[dict[Thing, Select[*tuple[Any, ...]]]] = {
    "project": select(projects.c.id.label("project_id")).where(projects.c.id == _ID),
    # A chat is stored as a thread. For a request it is none.
    "thread": _OF_THREAD.where(threads.c.id == _ID, threads.c.kind != ThreadKind.CHAT),
    "chat": _OF_THREAD.where(threads.c.id == _ID, threads.c.kind == ThreadKind.CHAT),
    "run": _OF_RUN.where(runs.c.id == _ID),
    "agent": _OF_RUN.join(agents, agents.c.run_id == runs.c.id).where(
        agents.c.id == _ID
    ),
    # No agent of a chat has a memory today. Should one get it, what it marks is for the
    # user of the chat alone.
    "point": select(points.c.project_id, private_to().label("owner_id"))
    .outerjoin(threads, threads.c.id == points.c.thread_id)
    .where(points.c.id == _ID),
    # A removed file is gone.
    "file": select(files.c.project_id, file_private_to().label("owner_id"))
    .outerjoin(threads, threads.c.id == files.c.chat_id)
    .where(files.c.id == _ID, files.c.removal.is_(None)),
}


class PlaceTable:
    """The places of all that an id can stand for, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def of(self, thing: Thing, id_: UUID | int) -> Place | None:
        """Return where something belongs, or nothing when nothing has the id."""
        rows = await self._connection.execute(_PLACES[thing], {"id": id_})
        row = rows.one_or_none()
        return None if row is None else Place(**row._mapping)
