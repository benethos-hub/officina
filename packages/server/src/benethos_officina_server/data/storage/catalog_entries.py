"""Keep what agents began with of the catalog: types, workflows and checks.

The text of each stands in the database once, however many agents refer to it. An entry
never changes. A file that says something else makes another one, and the agents from
before keep theirs.

An entry is read with the class of today. Where it does not fit that class any more,
the server can read neither the entry nor the agents that refer to it.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any, Final
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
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
# The space in which the ids of the entries are made.
_SPACE: Final = UUID("469cd622-b9d7-4f39-aa8f-862e9be57fb7")


def id_of(entry: CatalogEntry) -> UUID:
    """Return the id of an entry, which is made from its kind and its content."""
    return uuid5(_SPACE, f"{_KINDS[type(entry)]} {entry.model_dump_json()}")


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
            rows = await self._connection.execute(
                select(catalog_entries).where(catalog_entries.c.id.in_(missing))
            )
            for row in rows:
                content = json.dumps(row.content)
                self._known[row.id] = _CLASSES[row.kind].model_validate_json(content)
        return self._known
