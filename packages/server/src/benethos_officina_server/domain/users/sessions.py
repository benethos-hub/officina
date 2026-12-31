"""Sign a user in, say who is signed in and end a session."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from benethos_officina_common.users import Happened
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.users.brakes import Brakes, TooManyTriesError
from benethos_officina_server.domain.users.factors import Factors, Second
from benethos_officina_server.domain.users.names import name_key
from benethos_officina_server.domain.users.passkeys import Options
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.proofs import (
    Given,
    ProofRefusedError,
    Proofs,
)
from benethos_officina_server.domain.users.record import note, note_refused
from benethos_officina_server.domain.users.second_step import SecondSteps, StepOverError
from benethos_officina_server.domain.users.signed_in import (
    FirstStep,
    NewSession,
    SignedIn,
)
from benethos_officina_server.shared.users import Session, User

_log = logging.getLogger(__name__)
_MOST_OF_A_USER = 10
_SECRET_SIZE = 32
_LONGEST_BROWSER = 300
# A use is stored once in this time, so that not every request writes.
_USE_COUNTS_FOR = timedelta(minutes=1)


class SignInRefusedError(Exception):
    """The name or the password does not hold. It never says which of the two."""


class UnknownSessionError(LookupError):
    """The user has no session with this id."""


class SecondRefusedError(Exception):
    """The second factor is wrong. It does not say why."""


class PasswordRefusedError(Exception):
    """A new password cannot be taken. The text says why to a person."""


@dataclass(frozen=True)
class SessionLimits:
    """When a session ends: some time after its last use, and in any case."""

    unused: timedelta = timedelta(hours=8)
    whole: timedelta = timedelta(hours=24)


class Sessions:
    """The sessions of all users. They outlast a restart of the server."""

    def __init__(
        self,
        database: Database,
        passwords: Passwords,
        brakes: Brakes,
        proofs: Proofs,
        factors: Factors,
        limits: SessionLimits,
    ) -> None:
        self._database = database
        self._passwords = passwords
        self._brakes = brakes
        self._proofs = proofs
        self._factors = factors
        self._steps = SecondSteps()
        self._limits = limits
        # What is being added to the record. Nothing else would hold these tasks.
        self._noting: set[asyncio.Task[None]] = set()

    async def users_exist(self) -> bool:
        async with self._database.transaction() as data:
            return await data.users.exist()

    async def begin(
        self, name: str, password: str, address: str, browser: str, place: str
    ) -> NewSession | FirstStep:
        """Sign a user in. One with a second factor has to show it next.

        ``place`` is the name of the server in the address of the page.

        Raise ``SignInRefusedError`` or ``TooManyTriesError``. A name that nobody has
        takes as long as a wrong password and gets the same answer.
        """
        try:
            return await self._let_in(name_key(name), password, address, browser, place)
        except SignInRefusedError:
            self._note_refused(name_key(name), address)
            raise

    def _note_refused(self, key: str, address: str) -> None:
        """Add a refusal to the record without a wait.

        The record takes longer for some names than for others, and the time of the
        answer would tell which ones.
        """
        noting = asyncio.create_task(note_refused(self._database, key, address))
        self._noting.add(noting)
        noting.add_done_callback(self._noted)

    def _noted(self, noting: asyncio.Task[None]) -> None:
        self._noting.discard(noting)
        error = None if noting.cancelled() else noting.exception()
        if error is not None:
            _log.warning(
                "A refused sign-in is not in the record: %s", type(error).__name__
            )

    async def finish_record(self, within: float) -> None:
        """Wait for what is being added to the record, before the database is closed.

        A database that does not answer holds the end of the server up for ``within``
        seconds and no longer.
        """
        if not self._noting:
            return
        _, late = await asyncio.wait(set(self._noting), timeout=within)
        for noting in late:
            noting.cancel()
        if late:
            _log.warning("Refused sign-ins that are not in the record: %d", len(late))

    async def _let_in(
        self, key: str, password: str, address: str, browser: str, place: str
    ) -> NewSession | FirstStep:
        with self._brakes.trying(address, key) as this_try:
            async with self._database.transaction() as data:
                stored = await data.users.password_of(key)
            right = await self._passwords.matches(password, stored)
            if stored is None or not right:
                raise SignInRefusedError
            async with self._database.transaction() as data:
                user = await _who_may_come_in(data, key, stored)
                this_try.right = True
                if not await self._factors.has(data, user.id):
                    return await self._come_in(data, user, address, browser)
        secret = self._steps.begin(user, stored)
        return FirstStep(secret, user, await self._factors.ways(user.id, place))

    async def waiting(self, secret: str, place: str) -> FirstStep | None:
        """Return the sign-in that waits for a second factor, if there is one."""
        found = self._steps.find(secret)
        if found is None:
            return None
        ways = await self._factors.ways(found.user.id, place)
        return FirstStep(secret, found.user, ways)

    async def ask_device(self, secret: str, place: str) -> Options:
        """Ask a device for the second step. Raise ``StepOverError`` too."""
        found = self._steps.find(secret)
        if found is None:
            raise StepOverError
        return await self._factors.ask_device(found.user.id, place, found.id)

    async def take_second_step(
        self, secret: str, second: Second, address: str, browser: str
    ) -> NewSession:
        """End a sign-in with the second factor.

        Raise ``SecondRefusedError``, ``TooManyTriesError``, or ``StepOverError`` when
        none waits any more.
        """
        waiting = self._steps.try_once(secret)
        user = waiting.user
        try:
            right = await self._factors.takes(user.id, second, address, waiting.id)
        except TooManyTriesError:
            # That was no try. Another way can still be right.
            self._steps.give_back(waiting)
            raise
        key = name_key(user.name)
        if not right:
            await note_refused(self._database, key, address)
            raise SecondRefusedError
        self._steps.end(secret)
        async with self._database.transaction() as data:
            try:
                user = await _who_may_come_in(data, key, waiting.stored)
            except SignInRefusedError:
                raise StepOverError from None
            return await self._come_in(data, user, address, browser)

    async def _come_in(
        self, data: Transaction, user: User, address: str, browser: str
    ) -> NewSession:
        now = datetime.now(UTC)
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
        self._steps.end(secret)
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
            if await data.sessions.end_of_user(user_id, but=signed_in.session_id):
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
            self._factors.forget_wrong_codes(user.id)
            await data.sessions.end_of_user(user.id)
            return await self._new(data, user, browser, now, password_due=False)


async def _who_may_come_in(data: Transaction, key: str, stored: str) -> User:
    """Return the user of a password that was right, or raise ``SignInRefusedError``.

    Checking took a while. The password can be another one by now.
    """
    user = await data.users.lock(key)
    if (
        user is None
        or await data.users.password_of(key) != stored
        or not user.active
        or (
            user.one_time_until is not None and user.one_time_until <= datetime.now(UTC)
        )
    ):
        raise SignInRefusedError
    return user


def _hash(secret: str) -> bytes:
    # The secret is random and long. It needs no slow hash.
    return hashlib.sha256(secret.encode()).digest()
