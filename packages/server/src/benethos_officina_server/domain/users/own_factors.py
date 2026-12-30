"""Let users add and remove their own second factors."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import segno

from benethos_officina_common.users import Happened
from benethos_officina_server.data.sealing import Seal
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.users.codes import (
    RECOVERY_CODES,
    address_for_app,
    as_text,
    new_recovery_code,
    new_secret,
    read_recovery_code,
    step_of,
)
from benethos_officina_server.domain.users.factors import Factors, hash_of, purpose_of
from benethos_officina_server.domain.users.names import checked_name, name_key
from benethos_officina_server.domain.users.proofs import Given, Proofs
from benethos_officina_server.domain.users.record import note
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.shared.users import CodeApp

_MOST = 10
_WITHIN = timedelta(minutes=15)


class FactorRefusedError(Exception):
    """A second factor cannot be added. The text says why to a person."""


class WrongCodeError(Exception):
    """The first code of a new app is wrong."""


class UnknownFactorError(LookupError):
    """The user has no second factor with this id."""


@dataclass(frozen=True)
class NewApp:
    """What an app needs. It goes to its person once."""

    secret: str = field(repr=False)
    # A picture of the secret, as an address that holds the picture itself.
    picture: str = field(repr=False)


@dataclass(frozen=True)
class OwnFactors:
    """The second factor of a user, without any secret."""

    apps: list[CodeApp]
    codes_left: int
    # Whether the server has the key that it needs for one.
    possible: bool


@dataclass(frozen=True)
class _Begun:
    secret: bytes = field(repr=False)
    until: datetime


class FactorsOfUsers:
    """What users do with their own second factors.

    A change ends the other sessions of the user. A proof that does not hold raises
    ``ProofRefusedError`` or ``TooManyTriesError``.
    """

    def __init__(
        self, database: Database, seal: Seal | None, proofs: Proofs, factors: Factors
    ) -> None:
        self._database = database
        self._seal = seal
        self._proofs = proofs
        self._factors = factors
        # The app that is being added in a session. A restart forgets it.
        self._begun: dict[UUID, _Begun] = {}

    async def read(self, user_id: UUID) -> OwnFactors:
        async with self._database.transaction() as data:
            return OwnFactors(
                await data.factors.apps_of(user_id),
                await data.factors.codes_left(user_id),
                self._seal is not None,
            )

    async def begin_app(self, signed_in: SignedIn, given: Given) -> NewApp:
        """Make a secret for an app, or raise ``FactorRefusedError``."""
        self._needs_a_seal()
        user, session_id = signed_in.user, signed_in.session_id
        await self._proofs.check(user, given)
        async with self._database.transaction() as data:
            _refuse_too_many(await data.factors.apps_of(user.id))
        now = datetime.now(UTC)
        self._begun = {of: one for of, one in self._begun.items() if one.until > now}
        secret = new_secret()
        if session_id is not None:
            self._begun[session_id] = _Begun(secret, now + _WITHIN)
        picture = segno.make(address_for_app(secret, user.name), error="m")
        return NewApp(as_text(secret), picture.svg_data_uri(scale=4, light="white"))

    async def add_app(
        self, signed_in: SignedIn, name: str, code: str, address: str
    ) -> list[str] | None:
        """Store the app that was begun, with its first code.

        Return recovery codes with the first second factor of a user. They go to their
        person once. Raise ``FactorRefusedError``, ``NameRefusedError`` or
        ``WrongCodeError``.
        """
        seal = self._needs_a_seal()
        name = checked_name(name, "an app")
        user_id, now = signed_in.user.id, datetime.now(UTC)
        session_id = signed_in.session_id or uuid4()
        begun = self._begun.get(session_id)
        if begun is None or begun.until <= now:
            raise FactorRefusedError("The time to add the app is over. Begin again.")
        step = step_of(begun.secret, code, now)
        if step is None:
            raise WrongCodeError
        app_id = uuid4()
        sealed = seal.close(as_text(begun.secret), purpose_of(app_id))
        async with self._database.transaction() as data:
            await data.users.lock_one(user_id)
            # A session that ended since the begin can belong to somebody else.
            if session_id not in {
                one.id for one in await data.sessions.of_user(user_id)
            }:
                raise FactorRefusedError("The session ended. Sign in again.")
            existing = await data.factors.apps_of(user_id)
            _refuse_too_many(existing)
            if name_key(name) in {name_key(one.name) for one in existing}:
                raise FactorRefusedError("There is an app with this name already.")
            codes = None
            if not await self._factors.has(data, user_id):
                codes = await _new_codes(data, seal, user_id)
            await data.factors.add_app(
                user_id, CodeApp(app_id, name, sealed, step, now, None)
            )
            await data.sessions.end_of_user(user_id, but=session_id)
            await note(data, Happened.FACTOR_ADDED, address, user_id, about=name)
        self._begun.pop(session_id, None)
        return codes

    async def remove_app(self, signed_in: SignedIn, app_id: UUID, given: Given) -> None:
        """Remove an app. The recovery codes go with the last second factor.

        Raise ``UnknownFactorError``.
        """
        user = signed_in.user
        stored = await self._proofs.check(user, given)
        async with self._database.transaction() as data:
            await self._proofs.still_holds(data, user, stored)
            name = await data.factors.remove_app(user.id, app_id)
            if name is None:
                raise UnknownFactorError(str(app_id))
            if not await self._factors.has(data, user.id):
                await data.factors.replace_codes(user.id, ())
            await data.sessions.end_of_user(user.id, but=signed_in.session_id)
            await note(
                data, Happened.FACTOR_REMOVED, given.address, user.id, about=name
            )

    async def make_recovery_codes(self, signed_in: SignedIn, given: Given) -> list[str]:
        """Make recovery codes in place of all that the user has.

        Raise ``FactorRefusedError`` without a second factor.
        """
        seal, user = self._needs_a_seal(), signed_in.user
        stored = await self._proofs.check(user, given)
        async with self._database.transaction() as data:
            await self._proofs.still_holds(data, user, stored)
            if not await self._factors.has(data, user.id):
                raise FactorRefusedError("Recovery codes come with a second factor.")
            codes = await _new_codes(data, seal, user.id)
            await note(data, Happened.RECOVERY_CODES_MADE, given.address, user.id)
        return codes

    def _needs_a_seal(self) -> Seal:
        if self._seal is None:
            raise FactorRefusedError(
                "The server has no key to keep a second factor with."
            )
        return self._seal


async def _new_codes(data: Transaction, seal: Seal, user_id: UUID) -> list[str]:
    codes = [new_recovery_code() for _ in range(RECOVERY_CODES)]
    read = [read_recovery_code(one) or "" for one in codes]
    await data.factors.replace_codes(
        user_id, [hash_of(seal, user_id, one) for one in read]
    )
    return codes


def _refuse_too_many(existing: list[CodeApp]) -> None:
    if len(existing) >= _MOST:
        raise FactorRefusedError(f"A user has at most {_MOST} apps.")
