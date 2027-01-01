"""Read and write the second factors of the users."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, insert, select, union_all, update
from sqlalchemy.dialects.postgresql import insert as insert_or_skip
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.tables.columns import by_key
from benethos_officina_server.data.storage.tables.users import (
    code_apps,
    passkey_devices,
    recovery_codes,
)
from benethos_officina_server.shared.users import CodeApp, Device


class FactorTable:
    """The apps, the devices with a passkey and the recovery codes, inside one
    transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add_app(self, user_id: UUID, app: CodeApp) -> None:
        await self._connection.execute(
            insert(code_apps).values(
                id=app.id,
                user_id=user_id,
                name=app.name,
                secret=app.secret,
                last_step=app.last_step,
                added_at=app.added_at,
            )
        )

    async def apps_of(self, user_id: UUID) -> list[CodeApp]:
        """Return the apps of a user, the oldest first."""
        rows = await self._connection.execute(
            select(
                *by_key(
                    code_apps.c.id,
                    code_apps.c.name,
                    code_apps.c.secret,
                    code_apps.c.last_step,
                    code_apps.c.added_at,
                    code_apps.c.used_at,
                )
            )
            .where(code_apps.c.user_id == user_id)
            .order_by(code_apps.c.added_at, code_apps.c.id)
        )
        return [CodeApp(**row._mapping) for row in rows]

    async def names_by_user(self) -> dict[UUID, list[str]]:
        """Return the names of the second factors of each user."""
        both = union_all(
            select(
                passkey_devices.c.user_id,
                passkey_devices.c.name,
                passkey_devices.c.added_at,
            ),
            select(code_apps.c.user_id, code_apps.c.name, code_apps.c.added_at),
        ).subquery()
        rows = await self._connection.execute(
            select(both.c.user_id, both.c.name).order_by(both.c.added_at, both.c.name)
        )
        found: dict[UUID, list[str]] = {}
        for user_id, name in rows:
            found.setdefault(user_id, []).append(name)
        return found

    async def take_step(self, app_id: UUID, step: int, time: datetime) -> bool:
        """Use up a step of an app. Return ``False`` when that happened already."""
        taken = await self._connection.scalar(
            update(code_apps)
            .where(code_apps.c.id == app_id, code_apps.c.last_step < step)
            .values(last_step=step, used_at=time)
            .returning(code_apps.c.id)
        )
        return taken is not None

    async def remove_app(self, user_id: UUID, app_id: UUID) -> str | None:
        """Remove an app of a user and return its name.

        Return ``None`` when the user has no such app.
        """
        name: str | None = await self._connection.scalar(
            delete(code_apps)
            .where(code_apps.c.id == app_id, code_apps.c.user_id == user_id)
            .returning(code_apps.c.name)
        )
        return name

    async def add_device(self, user_id: UUID, device: Device) -> bool:
        """Store a device. Return ``False`` when its passkey is stored already."""
        added = await self._connection.scalar(
            insert_or_skip(passkey_devices)
            .values(
                id=device.id,
                user_id=user_id,
                name=device.name,
                place=device.place,
                credential_id=device.credential_id,
                credential=device.credential,
                counter=device.counter,
                added_at=device.added_at,
            )
            .on_conflict_do_nothing(index_elements=["credential_id"])
            .returning(passkey_devices.c.id)
        )
        return added is not None

    async def devices_of(self, user_id: UUID) -> list[Device]:
        """Return the devices of a user, the oldest first."""
        rows = await self._connection.execute(
            select(
                passkey_devices.c.id,
                passkey_devices.c.name,
                passkey_devices.c.place,
                passkey_devices.c.credential_id,
                passkey_devices.c.credential,
                passkey_devices.c.counter,
                passkey_devices.c.added_at,
                passkey_devices.c.used_at,
            )
            .where(passkey_devices.c.user_id == user_id)
            .order_by(passkey_devices.c.added_at, passkey_devices.c.id)
        )
        return [Device(**row._mapping) for row in rows]

    async def use_device(self, device_id: UUID, counter: int, time: datetime) -> bool:
        """Store a use. Return ``False`` when the counter did not grow.

        A device that does not count says 0 each time.
        """
        known = passkey_devices.c.counter
        grew = known < counter if counter else known == 0
        used = await self._connection.scalar(
            update(passkey_devices)
            .where(passkey_devices.c.id == device_id, grew)
            .values(counter=counter, used_at=time)
            .returning(passkey_devices.c.id)
        )
        return used is not None

    async def remove_device(self, user_id: UUID, device_id: UUID) -> str | None:
        """Remove a device of a user and return its name.

        Return ``None`` when the user has no such device.
        """
        name: str | None = await self._connection.scalar(
            delete(passkey_devices)
            .where(
                passkey_devices.c.id == device_id, passkey_devices.c.user_id == user_id
            )
            .returning(passkey_devices.c.name)
        )
        return name

    async def replace_codes(self, user_id: UUID, hashes: Iterable[bytes]) -> None:
        """Store recovery codes in place of all that the user has."""
        await self._remove_codes(user_id)
        rows = [{"user_id": user_id, "code_hash": one} for one in hashes]
        if rows:
            await self._connection.execute(insert(recovery_codes), rows)

    async def use_code(self, user_id: UUID, code_hash: bytes) -> bool:
        """Use up a recovery code. Return ``False`` when the user has none such."""
        used = await self._connection.scalar(
            delete(recovery_codes)
            .where(
                recovery_codes.c.user_id == user_id,
                recovery_codes.c.code_hash == code_hash,
            )
            .returning(recovery_codes.c.user_id)
        )
        return used is not None

    async def codes_left(self, user_id: UUID) -> int:
        found: int | None = await self._connection.scalar(
            select(func.count())
            .select_from(recovery_codes)
            .where(recovery_codes.c.user_id == user_id)
        )
        return found or 0

    async def remove_all(self, user_id: UUID) -> None:
        """Remove every second factor of a user, with the recovery codes."""
        await self._remove_codes(user_id)
        for table in (code_apps, passkey_devices):
            await self._connection.execute(
                delete(table).where(table.c.user_id == user_id)
            )

    async def _remove_codes(self, user_id: UUID) -> None:
        await self._connection.execute(
            delete(recovery_codes).where(recovery_codes.c.user_id == user_id)
        )
