"""Keep a record of what happened to the users.

No entry holds a password, a code or a token. A name that nobody has is not repeated,
since somebody can have typed a password there.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from benethos_officina_common.users import Happened
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.shared.users import SignInEntry

_KEPT = timedelta(days=90)
# In place of an address, for what a command did.
AT_THE_SERVER = "the machine of the server"


@dataclass(frozen=True)
class RecordPage:
    """Some of the entries, the newest first."""

    entries: list[SignInEntry]
    older: bool
    total: int


class Record:
    """The record as it is read."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def page(
        self, most: int, after: int | None = None, user_id: UUID | None = None
    ) -> RecordPage:
        """Return the newest entries, or those that are older than the one ``after``.

        With ``user_id`` only those of one user count.
        """
        since = datetime.now(UTC) - _KEPT
        async with self._database.transaction() as data:
            found = await data.sign_ins.some(since, most + 1, after, user_id)
            total = await data.sign_ins.count(since, user_id)
        return RecordPage(found[:most], len(found) > most, total)


async def note(
    data: Transaction,
    kind: Happened,
    address: str,
    user_id: UUID | None,
    *,
    by: UUID | None = None,
    about: str | None = None,
) -> None:
    """Add an entry, and remove those that are too old.

    ``by`` is left out for what users did to their own account.
    """
    now = datetime.now(UTC)
    await data.sign_ins.add(now, kind, address, user_id, by, about)
    await data.sign_ins.remove_before(now - _KEPT)


async def note_refused(database: Database, name_key: str, address: str) -> None:
    """Add that a password did not hold."""
    async with database.transaction() as data:
        user_id = await data.users.id_of(name_key)
        await note(data, Happened.REFUSED, address, user_id)
