"""Read from the events how the newest load of each skill went."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any
from uuid import UUID

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.chat_access import seen_by
from benethos_officina_server.data.storage.project_access import in_readable
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.threads import (
    events,
    runs,
    threads,
)
from benethos_officina_server.shared.skill_loads import SkillLoad

_KIND = "skill_load_ended"


class SkillLoadTable:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def newest(
        self, skills: Collection[str], *, by: UUID
    ) -> dict[str, SkillLoad]:
        """Return the newest load of each of these skills that was loaded.

        It is one of a run that the user sees, in a project that the user reads.
        """
        found = {}
        # Each finds its row in an index, however often a skill was loaded.
        for skill in skills:
            query = (
                select(*by_key(*events.c))
                .join(runs, runs.c.id == events.c.run_id)
                .join(threads, threads.c.id == runs.c.thread_id)
                .where(
                    events.c.kind == _KIND,
                    events.c.data["skill"].astext == skill,
                    seen_by(by),
                    in_readable(by, threads.c.project_id),
                )
                .order_by(events.c.position.desc())
                .limit(1)
            )
            row = (await self._connection.execute(query)).one_or_none()
            if row is not None:
                found[skill] = _load_of(row)
        return found


def _load_of(row: Row[Any]) -> SkillLoad:
    missing = row.data["missing"]
    return SkillLoad(
        time=row.time,
        run_id=row.run_id,
        agent_id=row.agent_id,
        loaded=row.data["loaded"],
        looked=missing is not None,
        programs=tuple(missing["programs"]) if missing else (),
        python_packages=tuple(missing["python_packages"]) if missing else (),
    )
