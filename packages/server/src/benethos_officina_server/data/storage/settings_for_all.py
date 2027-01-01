"""Read and write what a person sets for all projects."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as insert_or_change
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.named import named, user_in
from benethos_officina_server.data.storage.tables.projects import settings_for_all
from benethos_officina_server.shared.settings_for_all import SettingsForAll


class SettingsForAllTable:
    """The one row of the settings for all projects, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def read(self, *, lock: bool = False) -> SettingsForAll:
        """Return the settings. Before the first change they are empty.

        With ``lock`` nobody else changes them until the end.
        """
        table = settings_for_all.c
        query = select(
            table.writing_rules,
            table.answer_language,
            table.new_project,
            table.changed_at,
            named(table.changed_by_user_id, "by_user"),
        )
        found = await self._connection.execute(
            query.with_for_update() if lock else query
        )
        row = found.one_or_none()
        if row is None:
            return SettingsForAll()
        return SettingsForAll(**{**row._mapping, "by_user": user_in(row.by_user)})

    async def keep(self, settings: SettingsForAll, by: UUID | None) -> None:
        """Store the settings in place of the ones before, with who does it."""
        fields = {
            "writing_rules": settings.writing_rules,
            "answer_language": settings.answer_language,
            "new_project": settings.new_project,
            "changed_by_user_id": by,
            "changed_at": func.clock_timestamp(),
        }
        await self._connection.execute(
            insert_or_change(settings_for_all)
            .values(is_only=True, **fields)
            .on_conflict_do_update(index_elements=["is_only"], set_=fields)
        )
