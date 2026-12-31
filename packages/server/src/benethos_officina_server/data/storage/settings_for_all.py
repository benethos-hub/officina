"""Read and write what a person sets for all projects."""

from __future__ import annotations

from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as insert_or_change
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.tables import settings_for_all
from benethos_officina_server.shared.records import SettingsForAll


class SettingsForAllTable:
    """The one row of the settings for all projects, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def read(self) -> SettingsForAll:
        """Return the settings. Before the first change they are empty."""
        table = settings_for_all.c
        found = await self._connection.execute(
            select(table.writing_rules, table.answer_language, table.new_project)
        )
        row = found.one_or_none()
        return SettingsForAll() if row is None else SettingsForAll(**row._mapping)

    async def keep(self, settings: SettingsForAll) -> None:
        """Store the settings in place of the ones before."""
        fields = asdict(settings)
        await self._connection.execute(
            insert_or_change(settings_for_all)
            .values(is_only=True, **fields)
            .on_conflict_do_update(index_elements=["is_only"], set_=fields)
        )
