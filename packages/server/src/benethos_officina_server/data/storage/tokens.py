"""Read and write the tokens of the users."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from benethos_officina_server.data.storage.user_tables import tokens
from benethos_officina_server.shared.users import Token

# The hash of the value is no part of a token that is read.
_TOKEN = (
    tokens.c.id,
    tokens.c.user_id,
    tokens.c.name,
    tokens.c.made_at,
    tokens.c.ends_at,
    tokens.c.used_at,
)


class TokenTable:
    """The tokens, inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, token: Token, value_hash: bytes) -> None:
        await self._connection.execute(
            insert(tokens).values(
                id=token.id,
                user_id=token.user_id,
                name=token.name,
                value_hash=value_hash,
                made_at=token.made_at,
                ends_at=token.ends_at,
            )
        )

    async def with_value(self, value_hash: bytes) -> Token | None:
        """Return the token whose value has this hash."""
        rows = await self._connection.execute(
            select(*_TOKEN).where(tokens.c.value_hash == value_hash)
        )
        row = rows.one_or_none()
        return None if row is None else Token(**row._mapping)

    async def of_user(self, user_id: UUID) -> list[Token]:
        """Return the tokens of a user, the newest first."""
        rows = await self._connection.execute(
            select(*_TOKEN)
            .where(tokens.c.user_id == user_id)
            .order_by(tokens.c.made_at.desc(), tokens.c.id)
        )
        return [Token(**row._mapping) for row in rows]

    async def use(self, token_id: UUID, time: datetime) -> None:
        """Store when a token was used last."""
        await self._connection.execute(
            update(tokens).where(tokens.c.id == token_id).values(used_at=time)
        )

    async def remove(self, user_id: UUID, token_id: UUID) -> bool:
        """Remove a token of a user. Return ``False`` when the user has none such."""
        removed = await self._connection.scalar(
            delete(tokens)
            .where(tokens.c.id == token_id, tokens.c.user_id == user_id)
            .returning(tokens.c.id)
        )
        return removed is not None
