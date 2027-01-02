"""Read and write the users."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, delete, exists, select, update
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_common.users import Role
from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.users import users
from benethos_officina_server.shared.users import User

# The hash of the password is no part of a user that is read.
_USER = by_key(
    users.c.id,
    users.c.name,
    users.c.role,
    users.c.active,
    users.c.one_time_until,
    users.c.password_set_at,
    users.c.created_at,
    users.c.last_sign_in_at,
)


class UserTable:
    """The users, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(
        self,
        user_id: UUID,
        name: str,
        name_key: str,
        password: str,
        one_time_until: datetime,
        *,
        role: Role,
    ) -> User | None:
        """Store a user with the hash of a one-time password.

        Return ``None`` when the name is taken.
        """
        rows = await self._connection.execute(
            insert_or_skip(users)
            .values(
                id=user_id,
                name=name,
                name_key=name_key,
                role=role,
                active=True,
                password=password,
                one_time_until=one_time_until,
            )
            .on_conflict_do_nothing(index_elements=["name_key"])
            .returning(*_USER)
        )
        row = rows.one_or_none()
        return None if row is None else _user(row)

    async def exist(self) -> bool:
        """Say whether there is any user."""
        return bool(await self._connection.scalar(select(exists().select_from(users))))

    async def one(self, user_id: UUID) -> User | None:
        rows = await self._connection.execute(
            select(*_USER).where(users.c.id == user_id)
        )
        row = rows.one_or_none()
        return None if row is None else _user(row)

    async def all(self) -> list[User]:
        """Return every user, in the order of the names."""
        rows = await self._connection.execute(select(*_USER).order_by(users.c.name_key))
        return [_user(row) for row in rows]

    async def active(self) -> list[User]:
        """Return the users who are not switched off, in the order of the names."""
        rows = await self._connection.execute(
            select(*_USER).where(users.c.active).order_by(users.c.name_key)
        )
        return [_user(row) for row in rows]

    async def id_of(self, name_key: str) -> UUID | None:
        """Return the id of the user with a name."""
        found: UUID | None = await self._connection.scalar(
            select(users.c.id).where(users.c.name_key == name_key)
        )
        return found

    async def password_of(self, name_key: str) -> str | None:
        """Return the hash of the password of the user with a name."""
        found: str | None = await self._connection.scalar(
            select(users.c.password).where(users.c.name_key == name_key)
        )
        return found

    async def lock(self, name_key: str) -> User | None:
        """Return the user with a name and hold back other writers of it."""
        rows = await self._connection.execute(
            select(*_USER).where(users.c.name_key == name_key).with_for_update()
        )
        row = rows.one_or_none()
        return None if row is None else _user(row)

    async def lock_administrators(self) -> set[UUID]:
        """Return the active administrators and hold back other writers of them.

        They are locked in one order. So two who do that at once do not block each other
        for good.
        """
        rows = await self._connection.execute(
            select(users.c.id)
            .where(users.c.role == Role.ADMINISTRATOR, users.c.active)
            .order_by(users.c.id)
            .with_for_update()
        )
        return {row.id for row in rows}

    async def lock_one(self, user_id: UUID) -> User | None:
        """Return the user with an id and hold back other writers of it."""
        rows = await self._connection.execute(
            select(*_USER).where(users.c.id == user_id).with_for_update()
        )
        row = rows.one_or_none()
        return None if row is None else _user(row)

    async def hold(self, user_id: UUID) -> bool:
        """Keep a user from being removed or switched off until the end.

        Say whether there is one who is switched on. Others can hold the user at the
        same time, and change what is no key.
        """
        return user_id in await self.hold_all(user_id)

    async def hold_all(self, *user_ids: UUID) -> set[UUID]:
        """Hold several users at once. Return those who are there and switched on.

        Whoever manages the users locks the administrators and then the one whom it is
        about. They are held in the same order here. So neither waits for the other for
        good.
        """
        found = await self._connection.scalars(
            select(users.c.id)
            .where(users.c.id.in_(user_ids), users.c.active)
            .order_by(users.c.role != Role.ADMINISTRATOR, users.c.id)
            .with_for_update(read=True, key_share=True)
        )
        return set(found)

    async def rename(self, user_id: UUID, name: str, name_key: str) -> bool:
        """Give a user another name. Return ``False`` when it is taken."""
        try:
            async with self._connection.begin_nested():
                await self._connection.execute(
                    update(users)
                    .where(users.c.id == user_id)
                    .values(name=name, name_key=name_key)
                )
        except IntegrityError:
            return False
        return True

    async def give_role(self, user_id: UUID, role: Role) -> None:
        """Put a role in place of the one that a user has."""
        await self._connection.execute(
            update(users).where(users.c.id == user_id).values(role=role)
        )

    async def switch(self, user_id: UUID, *, active: bool) -> None:
        """Switch a user on or off."""
        await self._connection.execute(
            update(users).where(users.c.id == user_id).values(active=active)
        )

    async def remove(self, user_id: UUID) -> None:
        """Remove a user with all that the user signs in with."""
        await self._connection.execute(delete(users).where(users.c.id == user_id))

    async def give_password(
        self,
        user_id: UUID,
        password: str,
        one_time_until: datetime | None,
        set_at: datetime | None,
    ) -> None:
        """Store the hash of a password in place of the one before.

        A one-time password has an end, and one of the own choice a time it was set at.
        """
        await self._connection.execute(
            update(users)
            .where(users.c.id == user_id)
            .values(
                password=password,
                one_time_until=one_time_until,
                password_set_at=set_at,
            )
        )

    async def text_of(self, user_id: UUID) -> str | None:
        """Return what the agents of a user are to be told."""
        found: str | None = await self._connection.scalar(
            select(users.c.text).where(users.c.id == user_id)
        )
        return found

    async def write_text(self, user_id: UUID, text: str) -> None:
        """Store what the agents of a user are to be told."""
        await self._connection.execute(
            update(users).where(users.c.id == user_id).values(text=text)
        )

    async def signed_in(self, user_id: UUID, time: datetime) -> None:
        await self._connection.execute(
            update(users).where(users.c.id == user_id).values(last_sign_in_at=time)
        )

    async def use_up_one_time_password(self, user_id: UUID, time: datetime) -> None:
        """Let the one-time password of a user hold no longer than until a time."""
        await self._connection.execute(
            update(users).where(users.c.id == user_id).values(one_time_until=time)
        )


def _user(row: Row[*tuple[Any, ...]]) -> User:
    return User(**{**row._mapping, "role": Role(row.role)})
