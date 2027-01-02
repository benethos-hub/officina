"""Find the project or the chat that something belongs to, for the check of a right."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.shared.places import Place, Thing


class Places:
    """Knows where everything belongs that an id of a request can stand for."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def of(self, thing: Thing, id_: UUID | int, *, by: UUID) -> Place | None:
        """Return where something belongs, or nothing when nothing has the id.

        ``by`` is the user who asks.
        """
        async with self._database.transaction() as data:
            return await data.places.of(thing, id_, by=by)
