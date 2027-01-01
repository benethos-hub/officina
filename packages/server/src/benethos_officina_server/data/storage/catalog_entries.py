"""Keep what agents began with of the catalog: types, workflows and checks.

The text of each stands in the database once, however many agents refer to it. An entry
never changes. A file that says something else makes another one, and the agents from
before keep theirs.

An entry is read with the class of today. One that does not fit that class any more
cannot be read, and neither can the agents that refer to it. So the server looks at
every entry when it starts, and refuses a database that holds one of these.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final
from uuid import UUID, uuid5

from pydantic import ValidationError
from sqlalchemy import Text, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_server.data.storage.address import StorageError
from benethos_officina_server.data.storage.tables.threads import (
    CatalogEntryKind,
    catalog_entries,
)

CatalogEntry = AgentType | Workflow | Check
_CLASSES: Final[dict[CatalogEntryKind, type[CatalogEntry]]] = {
    "agent_type": AgentType,
    "workflow": Workflow,
    "check": Check,
}
_KINDS: Final = {one: kind for kind, one in _CLASSES.items()}
# The content as the text that the classes read.
_CONTENT: Final = catalog_entries.c.content.cast(Text).label("content")
# The space in which the ids of the entries are made.
_SPACE: Final = UUID("469cd622-b9d7-4f39-aa8f-862e9be57fb7")


def id_of(entry: CatalogEntry) -> UUID:
    """Return the id of an entry, which is made from its kind and its content."""
    return uuid5(_SPACE, f"{_KINDS[type(entry)]} {entry.model_dump_json()}")


def entry_of(kind: CatalogEntryKind, content: str) -> CatalogEntry:
    """Read a stored entry with its class, or raise ``ValidationError``."""
    return _CLASSES[kind].model_validate_json(content)


async def refuse_other_entries(connection: AsyncConnection) -> None:
    """Raise ``StorageError`` when a stored entry does not fit its class."""
    rows = await connection.execute(select(catalog_entries.c.kind, _CONTENT))
    for row in rows:
        try:
            entry_of(row.kind, row.content)
        except ValidationError:
            one = "an agent type" if row.kind == "agent_type" else f"a {row.kind}"
            raise StorageError(
                "The database belongs to another version of the server. It holds"
                f" {one} that this server cannot read. Make a new database."
            ) from None


class CatalogEntryTable:
    """The entries that agents refer to, inside one transaction.

    ``known`` holds those that any transaction has read, by their ids.
    """

    def __init__(
        self, connection: AsyncConnection, known: dict[UUID, CatalogEntry]
    ) -> None:
        self._connection = connection
        self._known = known

    async def add(self, entries: Iterable[CatalogEntry]) -> None:
        """Store those that are not there yet.

        What is known does not count here. The transaction that stored it can have been
        taken back.
        """
        rows = [
            {
                "id": id_of(one),
                "kind": _KINDS[type(one)],
                "name": one.name,
                "content": one.model_dump(mode="json"),
            }
            for one in entries
        ]
        await self._connection.execute(
            insert(catalog_entries).values(rows).on_conflict_do_nothing()
        )

    async def read(self, ids: Iterable[UUID]) -> Mapping[UUID, Any]:
        """Return the entries with these ids, and others that are known."""
        missing = set(ids) - self._known.keys()
        if missing:
            columns = catalog_entries.c.id, catalog_entries.c.kind, _CONTENT
            rows = await self._connection.execute(
                select(*columns).where(catalog_entries.c.id.in_(missing))
            )
            for row in rows:
                self._known[row.id] = entry_of(row.kind, row.content)
        return self._known
