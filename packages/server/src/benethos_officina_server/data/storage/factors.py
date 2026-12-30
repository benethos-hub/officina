"""Read and write the second factors of the users."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.user_tables import apps, recovery_codes
from benethos_officina_server.shared.users import CodeApp


class FactorTable:
    """The apps that show codes, and the recovery codes, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add_app(self, user_id: UUID, app: CodeApp) -> None:
        await self._connection.execute(
            insert(apps).values(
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
                apps.c.id,
                apps.c.name,
                apps.c.secret,
                apps.c.last_step,
                apps.c.added_at,
                apps.c.used_at,
            )
            .where(apps.c.user_id == user_id)
            .order_by(apps.c.added_at, apps.c.id)
        )
        return [CodeApp(**row._mapping) for row in rows]

    async def names_by_user(self) -> dict[UUID, list[str]]:
        """Return the names of the second factors of each user."""
        rows = await self._connection.execute(
            select(apps.c.user_id, apps.c.name).order_by(apps.c.added_at, apps.c.id)
        )
        found: dict[UUID, list[str]] = {}
        for user_id, name in rows:
            found.setdefault(user_id, []).append(name)
        return found

    async def take_step(self, app_id: UUID, step: int, time: datetime) -> bool:
        """Use up a step of an app. Return ``False`` when that happened already."""
        taken = await self._connection.scalar(
            update(apps)
            .where(apps.c.id == app_id, apps.c.last_step < step)
            .values(last_step=step, used_at=time)
            .returning(apps.c.id)
        )
        return taken is not None

    async def remove_app(self, user_id: UUID, app_id: UUID) -> str | None:
        """Remove an app of a user and return its name.

        Return ``None`` when the user has no such app.
        """
        name: str | None = await self._connection.scalar(
            delete(apps)
            .where(apps.c.id == app_id, apps.c.user_id == user_id)
            .returning(apps.c.name)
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
        await self._connection.execute(delete(apps).where(apps.c.user_id == user_id))

    async def _remove_codes(self, user_id: UUID) -> None:
        await self._connection.execute(
            delete(recovery_codes).where(recovery_codes.c.user_id == user_id)
        )
