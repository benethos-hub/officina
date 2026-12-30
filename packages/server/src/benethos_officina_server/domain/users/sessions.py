"""Sign a user in, say who is signed in and end a session."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from benethos_officina_common.users import Happened
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.users.brakes import Brakes
from benethos_officina_server.domain.users.names import name_key
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.proofs import (
    Given,
    ProofRefusedError,
    Proofs,
)
from benethos_officina_server.domain.users.record import note, note_refused
from benethos_officina_server.shared.users import Session, User

_MOST_OF_A_USER = 10
_SECRET_SIZE = 32
_LONGEST_BROWSER = 300
# A use is stored once in this time, so that not every request writes.
_USE_COUNTS_FOR = timedelta(minutes=1)


class SignInRefusedError(Exception):
    """The name or the password does not hold. It never says which of the two."""


class UnknownSessionError(LookupError):
    """The user has no session with this id."""


class PasswordRefusedError(Exception):
    """A new password cannot be taken. The text says why to a person."""


@dataclass(frozen=True)
class SessionLimits:
    """When a session ends: some time after its last use, and in any case."""

    unused: timedelta = timedelta(hours=8)
    whole: timedelta = timedelta(hours=24)


@dataclass(frozen=True)
class SignedIn:
    """A user, and the session that a request came with."""

    # Missing for a program that came with a token.
    session_id: UUID | None
    user: User
    # The user came with a one-time password and has to choose one of their own.
    password_due: bool


@dataclass(frozen=True)
class NewSession:
    """A session that begins. The secret goes to the browser and is not kept."""

    secret: str = field(repr=False)
    signed_in: SignedIn


class Sessions:
    """The sessions of all users. They outlast a restart of the server."""

    def __init__(
        self,
        database: Database,
        passwords: Passwords,
        brakes: Brakes,
        proofs: Proofs,
        limits: SessionLimits,
    ) -> None:
        self._database = database
        self._passwords = passwords
        self._brakes = brakes
        self._proofs = proofs
        self._limits = limits

    async def users_exist(self) -> bool:
        async with self._database.transaction() as data:
            return await data.users.exist()

    async def begin(
        self, name: str, password: str, address: str, browser: str
    ) -> NewSession:
        """Sign a user in.

        Raise ``SignInRefusedError`` or ``TooManyTriesError``. A name that nobody has
        takes as long as a wrong password and gets the same answer.
        """
        try:
            return await self._let_in(name_key(name), password, address, browser)
        except SignInRefusedError:
            await note_refused(self._database, name_key(name), address)
            raise

    async def _let_in(
        self, key: str, password: str, address: str, browser: str
    ) -> NewSession:
        with self._brakes.trying(address, key) as this_try:
            async with self._database.transaction() as data:
                stored = await data.users.password_of(key)
            if not await self._passwords.matches(password, stored):
                raise SignInRefusedError
            async with self._database.transaction() as data:
                user = await data.users.lock(key)
                now = datetime.now(UTC)
                # Checking took a while. The password can be another one by now.
                if (
                    user is None
                    or await data.users.password_of(key) != stored
                    or not user.active
                    or (user.one_time_until is not None and user.one_time_until <= now)
                ):
                    raise SignInRefusedError
                this_try.right = True
                due = user.one_time_until is not None
                # A one-time password holds for this one sign-in.
                if due:
                    await data.users.use_up_one_time_password(user.id, now)
                await data.users.signed_in(user.id, now)
                await note(data, Happened.SIGNED_IN, address, user.id)
                return await self._new(data, user, browser, now, password_due=due)

    async def _new(
        self,
        data: Transaction,
        user: User,
        browser: str,
        now: datetime,
        *,
        password_due: bool,
    ) -> NewSession:
        await data.sessions.end_old(now - self._limits.whole, now - self._limits.unused)
        for old in (await data.sessions.of_user(user.id))[_MOST_OF_A_USER - 1 :]:
            await data.sessions.end(old.id)
        secret = secrets.token_urlsafe(_SECRET_SIZE)
        session = Session(uuid4(), user.id, browser[:_LONGEST_BROWSER], now, now)
        await data.sessions.add(session, _hash(secret))
        return NewSession(secret, SignedIn(session.id, user, password_due))

    async def find(self, secret: str, *, used: bool) -> SignedIn | None:
        """Return who is signed in with a session, or ``None`` when it does not count.

        ``used`` says whether a person did something with it. That keeps it going.
        """
        now = datetime.now(UTC)
        async with self._database.transaction() as data:
            session = await data.sessions.with_secret(_hash(secret))
            if session is None or self._has_ended(session, now):
                return None
            user = await data.users.one(session.user_id)
            if user is None or not user.active:
                return None
            if used and now - session.used_at >= _USE_COUNTS_FOR:
                await data.sessions.use(session.id, now)
            return SignedIn(session.id, user, user.one_time_until is not None)

    async def count_by_user(self, data: Transaction) -> dict[UUID, int]:
        """Return how many sessions of each user still count."""
        now = datetime.now(UTC)
        return await data.sessions.count_by_user(
            now - self._limits.whole, now - self._limits.unused
        )

    def _has_ended(self, session: Session, now: datetime) -> bool:
        return (
            now - session.begun_at >= self._limits.whole
            or now - session.used_at >= self._limits.unused
        )

    async def end(self, secret: str) -> None:
        """Sign out. A session that does not count any more is no error."""
        async with self._database.transaction() as data:
            session = await data.sessions.with_secret(_hash(secret))
            if session is not None:
                await data.sessions.end(session.id)

    async def of_user(self, user_id: UUID) -> list[Session]:
        """Return the sessions of a user that count, the last one used first."""
        now = datetime.now(UTC)
        async with self._database.transaction() as data:
            found = await data.sessions.of_user(user_id)
        return [one for one in found if not self._has_ended(one, now)]

    async def end_one(self, user_id: UUID, session_id: UUID, address: str) -> None:
        """End a session of a user, or raise ``UnknownSessionError``."""
        async with self._database.transaction() as data:
            if session_id not in {
                one.id for one in await data.sessions.of_user(user_id)
            }:
                raise UnknownSessionError(str(session_id))
            await data.sessions.end(session_id)
            await note(data, Happened.SESSIONS_ENDED, address, user_id)

    async def end_others(self, signed_in: SignedIn, address: str) -> None:
        """End every session of a user but the one that asks."""
        user_id = signed_in.user.id
        async with self._database.transaction() as data:
            others = [
                one.id
                for one in await data.sessions.of_user(user_id)
                if one.id != signed_in.session_id
            ]
            for one in others:
                await data.sessions.end(one)
            if others:
                await note(data, Happened.SESSIONS_ENDED, address, user_id)

    async def change_password(
        self, signed_in: SignedIn, given: Given, new: str, browser: str
    ) -> NewSession:
        """Take a new password of a user. Every session ends and a new one begins.

        Nothing has to be given after a one-time password. Raise ``ProofRefusedError``,
        ``PasswordRefusedError`` or ``TooManyTriesError``.
        """
        key = name_key(signed_in.user.name)
        if name_key(new) == key:
            raise PasswordRefusedError("The password is the name of the user.")
        if signed_in.password_due:
            async with self._database.transaction() as data:
                stored = await data.users.password_of(key)
        else:
            stored = await self._proofs.check(signed_in.user, given)
        if await self._passwords.matches(new, stored):
            raise PasswordRefusedError("The new password is the one until now.")
        hashed = await self._passwords.hash(new)
        async with self._database.transaction() as data:
            user = await data.users.lock(key)
            # Hashing took a while. Somebody else can have given the user a password,
            # and the session can have ended.
            if user is None or await data.users.password_of(key) != stored:
                raise ProofRefusedError
            going_on = {one.id for one in await data.sessions.of_user(user.id)}
            if signed_in.session_id not in going_on:
                raise ProofRefusedError
            now = datetime.now(UTC)
            await data.users.give_password(user.id, hashed, None, now)
            await note(data, Happened.PASSWORD_CHANGED, given.address, user.id)
            await data.sessions.end_of_user(user.id)
            return await self._new(data, user, browser, now, password_due=False)


def _hash(secret: str) -> bytes:
    # The secret is random and long. It needs no slow hash.
    return hashlib.sha256(secret.encode()).digest()
