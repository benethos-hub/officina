"""What an administrator does with the users.

Nobody does it to the own user, except for the name. Whoever does it is looked up once
more, and every administrator is held until it is done. So of two who take the mark from
each other at the same time only the first one does, and one administrator is left.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from benethos_officina_common.users import Happened
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.chats.leaving import ChatsLeftBehind
from benethos_officina_server.domain.rights import NotAllowedError
from benethos_officina_server.domain.users.factors import Factors
from benethos_officina_server.domain.users.names import checked_name, name_key
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.proofs import Given, Proofs
from benethos_officina_server.domain.users.record import note
from benethos_officina_server.domain.users.sessions import Sessions
from benethos_officina_server.domain.users.users import (
    TAKEN,
    OneTimePassword,
    UserRefusedError,
    end_all,
    one_time,
)
from benethos_officina_server.shared.users import User


class UnknownUserError(LookupError):
    """There is no user with this id."""


@dataclass(frozen=True)
class Account:
    """A user with what belongs to them."""

    user: User
    # How many sessions are open.
    sessions: int = 0
    # The names of the tokens that did not end yet.
    tokens: tuple[str, ...] = ()
    # The names of the second factors.
    factors: tuple[str, ...] = ()


class Accounts:
    """The users, for an administrator.

    ``by`` is the one who asks. Each method can raise ``NotAllowedError`` when the mark
    is gone by now, and ``UserRefusedError``. Those about one user can raise
    ``UnknownUserError``, and those that check a proof ``ProofRefusedError`` and
    ``TooManyTriesError``.
    """

    def __init__(
        self,
        database: Database,
        passwords: Passwords,
        proofs: Proofs,
        sessions: Sessions,
        factors: Factors,
        chats: ChatsLeftBehind,
    ) -> None:
        self._database = database
        self._passwords = passwords
        self._proofs = proofs
        self._sessions = sessions
        self._factors = factors
        self._chats = chats

    async def all(self) -> list[Account]:
        """Return every user, in the order of the names."""
        async with self._database.transaction() as data:
            return await self._read(data, await data.users.all())

    async def _read(self, data: Transaction, users: list[User]) -> list[Account]:
        sessions = await self._sessions.count_by_user(data)
        tokens = await data.tokens.names_by_user(datetime.now(UTC))
        factors = await data.factors.names_by_user()
        return [
            Account(
                one,
                sessions.get(one.id, 0),
                tuple(tokens.get(one.id, ())),
                tuple(factors.get(one.id, ())),
            )
            for one in users
        ]

    async def make(
        self, by: User, given: Given, name: str, *, administrator: bool
    ) -> tuple[Account, OneTimePassword]:
        """Make a user with a one-time password. A bad name raises too."""
        made = one_time(checked_name(name, "a user"))
        stored = await self._proofs.check(by, given)
        hashed = await self._passwords.hash(made.password)
        async with self._managing(by) as data:
            await self._proofs.still_holds(data, by, stored)
            user = await data.users.add(
                uuid4(),
                made.name,
                name_key(made.name),
                hashed,
                made.holds_until,
                administrator=administrator,
            )
            if user is None:
                raise UserRefusedError(TAKEN)
            await note(data, Happened.USER_MADE, given.address, user.id, by=by.id)
        return Account(user), made

    async def rename(self, by: User, given: Given, user_id: UUID, name: str) -> Account:
        """Give a user another name, the own one included. A bad name raises too.

        The name is a part of the way in.
        """
        name = checked_name(name, "a user")
        stored = await self._proofs.check(by, given)
        async with self._managing(by) as data:
            await self._proofs.still_holds(data, by, stored)
            await _locked(data, user_id)
            if not await data.users.rename(user_id, name, name_key(name)):
                raise UserRefusedError(TAKEN)
            await note(data, Happened.RENAMED, given.address, user_id, by=by.id)
            return await self._changed(data, user_id)

    async def mark(
        self, by: User, given: Given, user_id: UUID, *, administrator: bool
    ) -> Account:
        """Give another user the mark of an administrator, or take it."""
        _refuse_the_own(by, user_id)
        stored = await self._proofs.check(by, given)
        async with self._managing(by) as data:
            await self._proofs.still_holds(data, by, stored)
            user = await _locked(data, user_id)
            if user.administrator != administrator:
                await data.users.mark(user_id, administrator=administrator)
                kind = (
                    Happened.MADE_ADMINISTRATOR
                    if administrator
                    else Happened.MARK_TAKEN
                )
                await note(data, kind, given.address, user_id, by=by.id)
            return await self._changed(data, user_id)

    async def switch(
        self, by: User, given: Given, user_id: UUID, *, off: bool
    ) -> Account:
        """Switch another user off or on.

        Off ends the sessions and the tokens. It needs no proof, since it closes a way
        in. On brings none of them back.
        """
        _refuse_the_own(by, user_id)
        stored = None if off else await self._proofs.check(by, given)
        async with self._managing(by) as data:
            if stored is not None:
                await self._proofs.still_holds(data, by, stored)
            user = await _locked(data, user_id)
            if user.active == off:
                await data.users.switch(user_id, active=not off)
                await end_all(data, user_id)
                kind = Happened.SWITCHED_OFF if off else Happened.SWITCHED_ON
                await note(data, kind, given.address, user_id, by=by.id)
            return await self._changed(data, user_id)

    async def give_one_time_password(
        self, by: User, given: Given, user_id: UUID
    ) -> OneTimePassword:
        """Put a one-time password in place of the password of another user.

        The sessions and the tokens of the user end, and so does a wait for codes.
        """
        _refuse_the_own(by, user_id)
        stored = await self._proofs.check(by, given)
        made = one_time("")
        hashed = await self._passwords.hash(made.password)
        async with self._managing(by) as data:
            await self._proofs.still_holds(data, by, stored)
            user = await _locked(data, user_id)
            if not user.active:
                raise UserRefusedError("This user is switched off.")
            await data.users.give_password(user_id, hashed, made.holds_until, None)
            await end_all(data, user_id)
            kind = Happened.ONE_TIME_PASSWORD_GIVEN
            await note(data, kind, given.address, user_id, by=by.id)
        self._factors.forget_wrong_codes(user_id)
        return replace(made, name=user.name)

    async def end_sessions(self, by: User, given: Given, user_id: UUID) -> None:
        """End every session of another user."""
        _refuse_the_own(by, user_id)
        async with self._managing(by) as data:
            await _locked(data, user_id)
            await data.sessions.end_of_user(user_id)
            kind = Happened.SESSIONS_ENDED
            await note(data, kind, given.address, user_id, by=by.id)

    async def end_tokens(self, by: User, given: Given, user_id: UUID) -> None:
        """End every token of another user."""
        _refuse_the_own(by, user_id)
        async with self._managing(by) as data:
            await _locked(data, user_id)
            await data.tokens.end_of_user(user_id)
            await note(data, Happened.TOKENS_ENDED, given.address, user_id, by=by.id)

    async def take_factors(self, by: User, given: Given, user_id: UUID) -> None:
        """Take every second factor of another user away.

        Their sessions and tokens end.
        """
        _refuse_the_own(by, user_id)
        stored = await self._proofs.check(by, given)
        async with self._managing(by) as data:
            await self._proofs.still_holds(data, by, stored)
            await _locked(data, user_id)
            await data.factors.remove_all(user_id)
            await end_all(data, user_id)
            kind = Happened.FACTORS_TAKEN_AWAY
            await note(data, kind, given.address, user_id, by=by.id)
        self._factors.forget_wrong_codes(user_id)

    async def remove(self, by: User, given: Given, user_id: UUID) -> None:
        """Remove another user. What they did stays, and names nobody any more.

        Nothing brings the user back. So it needs a proof. What works or waits in the
        chats of the user is stopped in the same step.
        """
        _refuse_the_own(by, user_id)
        stored = await self._proofs.check(by, given)
        async with self._managing(by) as data:
            await self._proofs.still_holds(data, by, stored)
            await _locked(data, user_id)
            stopped = await self._chats.stop(data, user_id, by.id)
            await end_all(data, user_id)
            await data.factors.remove_all(user_id)
            await data.users.remove(user_id)
            await note(data, Happened.USER_REMOVED, given.address, user_id, by=by.id)
        self._factors.forget_wrong_codes(user_id)
        await self._chats.tell(stopped)

    @asynccontextmanager
    async def _managing(self, by: User) -> AsyncIterator[Transaction]:
        """Hold every administrator, and see that ``by`` still is one."""
        async with self._database.transaction() as data:
            if by.id not in await data.users.lock_administrators():
                raise NotAllowedError
            yield data

    async def _changed(self, data: Transaction, user_id: UUID) -> Account:
        (account,) = await self._read(data, [await _locked(data, user_id)])
        return account


async def _locked(data: Transaction, user_id: UUID) -> User:
    user = await data.users.lock_one(user_id)
    if user is None:
        raise UnknownUserError(str(user_id))
    return user


def _refuse_the_own(by: User, user_id: UUID) -> None:
    if by.id == user_id:
        raise UserRefusedError("Nobody does this to their own user.")
