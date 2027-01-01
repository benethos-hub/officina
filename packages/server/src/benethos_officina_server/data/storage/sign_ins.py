"""Read and write the record of what happened to the users."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, and_, delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.users import Happened
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.users import sign_ins, users
from benethos_officina_server.shared.users import Named, SignInEntry

_others = users.alias("others")


class SignInTable:
    """The record, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(
        self,
        time: datetime,
        kind: Happened,
        address: str,
        user_id: UUID | None,
        by_id: UUID | None,
        about: str | None,
    ) -> None:
        await self._connection.execute(
            insert(sign_ins).values(
                time=time,
                kind=kind.value,
                address=address,
                user_id=user_id,
                by_id=by_id,
                about=about,
            )
        )

    async def some(
        self, since: datetime, most: int, after: int | None, user_id: UUID | None
    ) -> list[SignInEntry]:
        """Return entries, the newest first."""
        wanted = _wanted(since, user_id)
        if after is not None:
            wanted = and_(wanted, sign_ins.c.number < after)
        rows = await self._connection.execute(
            select(
                *by_key(*sign_ins.c),
                users.c.name.label("user_name"),
                _others.c.name.label("by_name"),
            )
            .outerjoin(users, users.c.id == sign_ins.c.user_id)
            .outerjoin(_others, _others.c.id == sign_ins.c.by_id)
            .where(wanted)
            .order_by(sign_ins.c.number.desc())
            .limit(most)
        )
        return [
            SignInEntry(
                number=row.number,
                time=row.time,
                kind=Happened(row.kind),
                user=_named(row.user_id, row.user_name),
                by=_named(row.by_id, row.by_name),
                address=row.address,
                about=row.about,
            )
            for row in rows
        ]

    async def count(self, since: datetime, user_id: UUID | None) -> int:
        found: int | None = await self._connection.scalar(
            select(func.count()).select_from(sign_ins).where(_wanted(since, user_id))
        )
        return found or 0

    async def count_refused(self, since: datetime, user_id: UUID | None) -> int:
        """Count what was refused for one user, or for the names that nobody has."""
        found: int | None = await self._connection.scalar(
            select(func.count())
            .select_from(sign_ins)
            .where(
                sign_ins.c.time >= since,
                sign_ins.c.kind == Happened.REFUSED.value,
                sign_ins.c.user_id.is_not_distinct_from(user_id),
            )
        )
        return found or 0

    async def remove_before(self, time: datetime) -> None:
        """Remove the entries from before a time.

        One that somebody else removes is left to them. So nobody waits for it.
        """
        old = (
            select(sign_ins.c.number)
            .where(sign_ins.c.time < time)
            .with_for_update(skip_locked=True)
        )
        await self._connection.execute(
            delete(sign_ins).where(sign_ins.c.number.in_(old))
        )


def _wanted(since: datetime, user_id: UUID | None) -> ColumnElement[bool]:
    recent = sign_ins.c.time >= since
    return recent if user_id is None else and_(recent, sign_ins.c.user_id == user_id)


def _named(user_id: UUID | None, name: str | None) -> Named | None:
    return None if user_id is None else Named(user_id, name)
