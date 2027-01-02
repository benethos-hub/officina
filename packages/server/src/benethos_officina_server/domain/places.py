"""Find the project or the chat that something belongs to, and ask for a right there."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.users import OwnAccess
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.rights import (
    NotAllowedError,
    Right,
    Ruling,
    access_at,
    has_right_at,
)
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


async def need_right(
    data: Transaction,
    right: Right,
    thing: Thing,
    id_: UUID | int,
    *,
    by: UUID,
    unknown: type[Exception],
) -> OwnAccess:
    """Ask for a right inside the transaction that needs it. Return what ``by`` has.

    The server asked in front of the path already. An access can have ended since. What
    is changed is held first. Whoever gives an access or ends one holds the place as
    well, so the answer then counts until the end.

    Raise ``unknown`` with the id when ``by`` does not see the place, or when there is
    none, and ``NotAllowedError`` when ``by`` sees it and may not do this.
    """
    place = await data.places.of(thing, id_, by=by)
    if has_right_at(by, right, place) is Ruling.REFUSED:
        raise NotAllowedError(str(id_))
    has = None if place is None else access_at(by, place)
    if has is None:
        raise unknown(str(id_))
    return has
