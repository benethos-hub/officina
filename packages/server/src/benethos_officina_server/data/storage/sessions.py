"""Read and write the sessions of the users."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.tables.users import sessions
from benethos_officina_server.shared.users import Session

# What the browser holds is no part of a session that is read, and neither is its hash.
_SESSION = (
    sessions.c.id,
    sessions.c.user_id,
    sessions.c.browser,
    sessions.c.begun_at,
    sessions.c.used_at,
)


class SessionTable:
    """The sessions, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, session: Session, secret_hash: bytes) -> None:
        await self._connection.execute(
            insert(sessions).values(
                id=session.id,
                user_id=session.user_id,
                secret_hash=secret_hash,
                browser=session.browser,
                begun_at=session.begun_at,
                used_at=session.used_at,
            )
        )

    async def with_secret(self, secret_hash: bytes) -> Session | None:
        """Return the session whose secret has this hash."""
        rows = await self._connection.execute(
            select(*_SESSION).where(sessions.c.secret_hash == secret_hash)
        )
        row = rows.one_or_none()
        return None if row is None else Session(**row._mapping)

    async def of_user(self, user_id: UUID) -> list[Session]:
        """Return the sessions of a user, the one that was used last first."""
        rows = await self._connection.execute(
            select(*_SESSION)
            .where(sessions.c.user_id == user_id)
            .order_by(sessions.c.used_at.desc(), sessions.c.id)
        )
        return [Session(**row._mapping) for row in rows]

    async def count_by_user(
        self, begun_after: datetime, used_after: datetime
    ) -> dict[UUID, int]:
        """Return how many sessions each user has that began and were used after."""
        rows = await self._connection.execute(
            select(sessions.c.user_id, func.count())
            .where(sessions.c.begun_at > begun_after, sessions.c.used_at > used_after)
            .group_by(sessions.c.user_id)
        )
        return {user_id: count for user_id, count in rows}

    async def use(self, session_id: UUID, time: datetime) -> None:
        """Store when a session was used last."""
        await self._connection.execute(
            update(sessions).where(sessions.c.id == session_id).values(used_at=time)
        )

    async def end(self, session_id: UUID) -> None:
        await self._connection.execute(
            delete(sessions).where(sessions.c.id == session_id)
        )

    async def end_of_user(self, user_id: UUID, but: UUID | None = None) -> int:
        """End every session of a user, maybe but one. Return how many ended."""
        ended = delete(sessions).where(sessions.c.user_id == user_id)
        if but is not None:
            ended = ended.where(sessions.c.id != but)
        rows = await self._connection.execute(ended.returning(sessions.c.id))
        return len(rows.all())

    async def end_old(self, begun_before: datetime, used_before: datetime) -> None:
        """Remove the sessions that began, or were used last, before a time.

        One that somebody else works on is left to the next time. So two who remove at
        once never wait for each other.
        """
        old = (
            select(sessions.c.id)
            .where(
                or_(
                    sessions.c.begun_at < begun_before,
                    sessions.c.used_at < used_before,
                )
            )
            .with_for_update(skip_locked=True)
        )
        await self._connection.execute(delete(sessions).where(sessions.c.id.in_(old)))
