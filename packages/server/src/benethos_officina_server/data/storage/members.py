"""Read and write who has access to a project or a chat."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Label,
    Row,
    Select,
    Table,
    and_,
    delete,
    func,
    select,
)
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
        rows = await self._connection.execute(
            self._members()
            .where(self._table.c.place_id == place_id)
            .order_by(users.c.name_key)
        )
        return [_member(row) for row in rows]

    async def one(self, place_id: UUID, user_id: UUID) -> Member | None:
        """Return the access of a user to a place, or ``None`` without one."""
        rows = await self._connection.execute(
            self._members().where(self._is(place_id, user_id))
        )
        row = rows.one_or_none()
        return None if row is None else _member(row)

    async def give(self, place_id: UUID, user_id: UUID, access: Access) -> None:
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

    async def end(self, place_id: UUID, user_id: UUID) -> bool:
        """End the access of a user to a place. Say whether there was one."""
        ended = await self._connection.scalar(
            delete(self._table)
            .where(self._is(place_id, user_id))
            .returning(self._table.c.user_id)
        )
        return ended is not None

    def _members(self) -> Select[*tuple[Any, ...]]:
        """Select the accesses with the names of the users."""
        table = self._table
        return select(
            table.c.user_id, users.c.name, table.c.access, table.c.shared_at
        ).join(users, users.c.id == table.c.user_id)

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


def _member(row: Row[*tuple[Any, ...]]) -> Member:
    return Member(**{**row._mapping, "access": Access(row.access)})
