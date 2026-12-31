"""Make tokens for programs, and find the user behind one."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from benethos_officina_common.users import Happened
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.users.brakes import Brakes
from benethos_officina_server.domain.users.names import checked_name
from benethos_officina_server.domain.users.proofs import Given, Proofs
from benethos_officina_server.domain.users.record import note
from benethos_officina_server.shared.users import Token, User

# A search for secrets finds a token that was left in a file by its first letters. The
# hook of the repository and the memory of the agents know them.
BEGINS_WITH = "ofct_"
_SECRET_SIZE = 32
# How many a user has that did not end, and how long one that ended is still listed.
_MOST_OF_A_USER = 50
_LISTED_AFTER_ITS_END = timedelta(days=30)
MOST_DAYS = 365
# A use is stored once in this time, so that not every request writes.
_USE_COUNTS_FOR = timedelta(minutes=1)


class TokenRefusedError(Exception):
    """A token does not count. The answer does not say why."""


class TooManyTokensError(Exception):
    """The user has as many tokens as they may have. The text says it to a person."""

    def __init__(self) -> None:
        super().__init__(
            f"A user has at most {_MOST_OF_A_USER} tokens. Remove one that is not used."
        )


class UnknownTokenError(LookupError):
    """The user has no token with this id."""


@dataclass(frozen=True)
class NewToken:
    """A token that was just made. The value goes to its person and is not kept."""

    token: Token
    value: str = field(repr=False)


class Tokens:
    """The tokens of all users."""

    def __init__(self, database: Database, brakes: Brakes, proofs: Proofs) -> None:
        self._database = database
        self._brakes = brakes
        self._proofs = proofs

    async def make(self, user: User, name: str, days: int, given: Given) -> NewToken:
        """Make a token that ends after some days.

        Raise ``NameRefusedError``, ``TooManyTokensError``, ``ProofRefusedError`` or
        ``TooManyTriesError``.
        """
        name = checked_name(name, "a token")
        stored = await self._proofs.check(user, given)
        now = datetime.now(UTC)
        value = BEGINS_WITH + secrets.token_urlsafe(_SECRET_SIZE)
        token = Token(uuid4(), user.id, name, now, now + timedelta(days=days), None)
        async with self._database.transaction() as data:
            await self._proofs.still_holds(data, user, stored)
            await data.tokens.remove_ended(now - _LISTED_AFTER_ITS_END)
            going_on = [
                one for one in await data.tokens.of_user(user.id) if one.ends_at > now
            ]
            if len(going_on) >= _MOST_OF_A_USER:
                raise TooManyTokensError
            await data.tokens.add(token, _hash(value))
            await note(data, Happened.TOKEN_MADE, given.address, user.id, about=name)
        return NewToken(token, value)

    async def of_user(self, user_id: UUID) -> list[Token]:
        """Return the tokens of a user, the newest first.

        One that ended is among them for 30 days. It is removed when somebody makes a
        token.
        """
        since = datetime.now(UTC) - _LISTED_AFTER_ITS_END
        async with self._database.transaction() as data:
            found = await data.tokens.of_user(user_id)
        return [one for one in found if one.ends_at > since]

    async def remove(self, user_id: UUID, token_id: UUID, address: str) -> None:
        """End a token of a user, or raise ``UnknownTokenError``."""
        async with self._database.transaction() as data:
            name = await data.tokens.remove(user_id, token_id)
            if name is None:
                raise UnknownTokenError(str(token_id))
            await note(data, Happened.TOKEN_REMOVED, address, user_id, about=name)

    async def user_behind(self, value: str, address: str) -> User:
        """Return the user behind a token that a request came with.

        Raise ``TokenRefusedError``, or ``TooManyTriesError`` when too many wrong ones
        came from the address. A right one passes all the same. So a program with a
        wrong token does not lock out the others on its machine.
        """
        user = await self.user_of(value)
        if user is None:
            self._brakes.wrong_token(address)
            raise TokenRefusedError
        return user

    async def user_of(self, value: str) -> User | None:
        """Return the user behind a token, or ``None`` when it does not count."""
        now = datetime.now(UTC)
        async with self._database.transaction() as data:
            token = await data.tokens.with_value(_hash(value))
            if token is None or token.ends_at <= now:
                return None
            user = await data.users.one(token.user_id)
            if user is None or not user.active:
                return None
            if token.used_at is None or now - token.used_at >= _USE_COUNTS_FOR:
                await data.tokens.use(token.id, now)
            return user


def _hash(value: str) -> bytes:
    # The value is random and long. It needs no slow hash.
    return hashlib.sha256(value.encode()).digest()
