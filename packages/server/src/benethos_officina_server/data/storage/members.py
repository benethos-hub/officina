"""Read and write who has access to a project or a chat."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Label, Select, Table, and_, delete, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as insert_or_change
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.tables.users import users
from benethos_officina_server.shared.users import Member


class MemberTable:
    """Who has access to the places of one kind, inside one transaction.

    A place is a project or a chat. ``table`` holds the accesses to one of the two. It
    says nothing of who owns a place. An owner needs no row there and can have one.
    """

    def __init__(self, connection: AsyncConnection, table: Table) -> None:
        self._connection = connection
        self._table = table

    async def of(self, place_id: UUID) -> list[Member]:
        """Return who has access to a place, in the order of the names."""
        return await self._read(self._table.c.place_id == place_id)

    async def one(self, place_id: UUID, user_id: UUID) -> Member | None:
        """Return the access of a user to a place, or ``None`` without one."""
        return next(iter(await self._read(self._is(place_id, user_id))), None)

    async def give(self, place_id: UUID, user_id: UUID, access: Access) -> Member:
        """Give a user access to a place, or change the one that the user has.

        The user is held already. Without that an ``IntegrityError`` comes when
        somebody removes the user meanwhile.
        """
        table = self._table
        await self._connection.execute(
            insert_or_change(table)
            .values(place_id=place_id, user_id=user_id, access=access)
            .on_conflict_do_update(
                index_elements=[table.c.place_id, table.c.user_id],
                set_={"access": access},
            )
        )
        (member,) = await self._read(self._is(place_id, user_id))
        return member

    async def end(self, place_id: UUID, user_id: UUID) -> bool:
        """End the access of a user to a place. Say whether there was one."""
        ended = await self._connection.scalar(
            delete(self._table)
            .where(self._is(place_id, user_id))
            .returning(self._table.c.user_id)
        )
        return ended is not None

    async def end_all(self, place_id: UUID) -> set[UUID]:
        """End every access to a place. Return the users who had one."""
        ended = await self._connection.scalars(
            delete(self._table)
            .where(self._table.c.place_id == place_id)
            .returning(self._table.c.user_id)
        )
        return set(ended)

    async def to_any(self, place_ids: Collection[UUID]) -> list[tuple[UUID, UUID]]:
        """Return each access to one of these places, as the place and the user."""
        table = self._table
        rows = await self._connection.execute(
            select(table.c.place_id, table.c.user_id).where(
                table.c.place_id.in_(place_ids)
            )
        )
        return [(row.place_id, row.user_id) for row in rows]

    async def _read(self, which: ColumnElement[bool]) -> list[Member]:
        """Return accesses with the names of the users, in the order of the names."""
        table = self._table
        rows = await self._connection.execute(
            select(table.c.user_id, users.c.name, table.c.access, table.c.shared_at)
            .join(users, users.c.id == table.c.user_id)
            .where(which)
            .order_by(users.c.name_key)
        )
        return [
            Member(**{**row._mapping, "access": Access(row.access)}) for row in rows
        ]

    def _is(self, place_id: UUID, user_id: UUID) -> ColumnElement[bool]:
        """Leave one access, which a user has to a place."""
        table = self._table
        return and_(table.c.place_id == place_id, table.c.user_id == user_id)


def shared_with(
    table: Table, user_id: UUID, *, to_write: bool = False
) -> Select[tuple[UUID]]:
    """Select the ids of the places to which a user was given access, for a list.

    With ``to_write`` they are those in which the user can write. What the user owns
    is not looked up here.
    """
    found = select(table.c.place_id).where(table.c.user_id == user_id)
    return found.where(table.c.access == Access.WRITE) if to_write else found


def accesses_to(table: Table, place_id: ColumnElement[Any], label: str) -> Label[Any]:
    """Select to whom access to a place was given, for a query that reads the place.

    It is an object with an access for each id of a user, or nothing without any.
    """
    return (
        select(func.jsonb_object_agg(table.c.user_id, table.c.access, type_=JSONB))
        .where(table.c.place_id == place_id)
        .correlate_except(table)
        .scalar_subquery()
        .label(label)
    )
