"""Let users add and remove their own second factors."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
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
from benethos_officina_server.domain.users.passkeys import (
    Answer,
    Options,
    ask_to_make,
    read_new,
    takes_passkeys,
)
from benethos_officina_server.domain.users.proofs import Given, Proofs
from benethos_officina_server.domain.users.questions import Questions
from benethos_officina_server.domain.users.record import note
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.shared.users import CodeApp, Device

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

    devices: list[Device]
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
        # The same for a device.
        self._asked = Questions()

    async def read(self, user_id: UUID) -> OwnFactors:
        async with self._database.transaction() as data:
            return OwnFactors(
                await data.factors.devices_of(user_id),
                await data.factors.apps_of(user_id),
                await data.factors.codes_left(user_id),
                self._seal is not None,
            )

    async def begin_app(self, signed_in: SignedIn, given: Given) -> NewApp:
        """Make a secret for an app, or raise ``FactorRefusedError``."""
        self._needs_a_seal()
        user, session_id = signed_in.user, _session_of(signed_in)
        await self._proofs.check(user, given)
        async with self._database.transaction() as data:
            _refuse_too_many(await data.factors.apps_of(user.id), "apps")
        secret = new_secret()
        self._keep_begun(session_id, _Begun(secret, datetime.now(UTC) + _WITHIN))
        picture = segno.make(address_for_app(secret, user.name), error="m")
        return NewApp(as_text(secret), picture.svg_data_uri(scale=4, light="white"))

    def _keep_begun(self, session_id: UUID, begun: _Begun) -> None:
        """Keep a secret until its time is over, also when nobody asks again."""
        self._begun[session_id] = begun

        def forget() -> None:
            if self._begun.get(session_id) is begun:
                del self._begun[session_id]

        asyncio.get_running_loop().call_later(_WITHIN.total_seconds(), forget)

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
        session_id = _session_of(signed_in)
        begun = self._begun.get(session_id)
        if begun is None or begun.until <= now:
            raise FactorRefusedError("The time to add the app is over. Begin again.")
        step = step_of(begun.secret, code, now)
        if step is None:
            raise WrongCodeError
        app_id = uuid4()
        sealed = seal.close(as_text(begun.secret), purpose_of(app_id))
        app = CodeApp(app_id, name, sealed, step, now, None)

        async def store(data: Transaction) -> None:
            _refuse(name, await data.factors.apps_of(user_id), "apps")
            await data.factors.add_app(user_id, app)

        codes = await self._keep(signed_in, seal, name, address, store)
        self._begun.pop(session_id, None)
        return codes

    async def begin_device(
        self, signed_in: SignedIn, given: Given, place: str
    ) -> Options:
        """Ask a device for a new passkey, or raise ``FactorRefusedError``.

        ``place`` is the name of the server in the address of the page.
        """
        self._needs_a_seal()
        if not takes_passkeys(place):
            raise FactorRefusedError(
                "A passkey needs a name in the address of the page, such as localhost."
            )
        user, session_id = signed_in.user, _session_of(signed_in)
        await self._proofs.check(user, given)
        async with self._database.transaction() as data:
            existing = await data.factors.devices_of(user.id)
        _refuse_too_many(existing, "devices")
        here = [one for one in existing if one.place == place]
        asked = ask_to_make(place, user.id, user.name, here)
        self._asked.keep(session_id, asked)
        return asked.options

    async def add_device(
        self, signed_in: SignedIn, name: str, answer: Answer, address: str
    ) -> list[str] | None:
        """Store the device that was asked, with its answer.

        It returns what ``add_app`` returns. Raise ``FactorRefusedError``,
        ``NameRefusedError`` or ``PasskeyRefusedError``.
        """
        seal = self._needs_a_seal()
        name = checked_name(name, "a device")
        asked = self._asked.take(_session_of(signed_in))
        if asked is None:
            raise FactorRefusedError("The time to add the device is over. Begin again.")
        made = read_new(asked, answer)
        user_id = signed_in.user.id
        device = Device(
            uuid4(),
            name,
            answer.place,
            made.credential_id,
            made.credential,
            made.counter,
            datetime.now(UTC),
            None,
        )

        async def store(data: Transaction) -> None:
            _refuse(name, await data.factors.devices_of(user_id), "devices")
            if not await data.factors.add_device(user_id, device):
                raise FactorRefusedError("This passkey is stored already.")

        return await self._keep(signed_in, seal, name, address, store)

    async def ask_for_proof(self, signed_in: SignedIn, place: str) -> Options:
        """Ask a device for its part of a proof, or raise ``NoPasskeyError``.

        Raise ``FactorRefusedError`` too.
        """
        asks = _session_of(signed_in)
        return await self._factors.ask_device(signed_in.user.id, place, asks)

    async def _keep(
        self,
        signed_in: SignedIn,
        seal: Seal,
        name: str,
        address: str,
        store: Callable[[Transaction], Awaitable[None]],
    ) -> list[str] | None:
        """Store a second factor. Return recovery codes with the first one."""
        user_id, session_id = signed_in.user.id, signed_in.session_id
        async with self._database.transaction() as data:
            await data.users.lock_one(user_id)
            # A session that ended since the begin can belong to somebody else.
            going_on = {one.id for one in await data.sessions.of_user(user_id)}
            if session_id not in going_on:
                raise FactorRefusedError("The session ended. Sign in again.")
            first = not await self._factors.has(data, user_id)
            await store(data)
            codes = await _new_codes(data, seal, user_id) if first else None
            await data.sessions.end_of_user(user_id, but=session_id)
            await note(data, Happened.FACTOR_ADDED, address, user_id, about=name)
        return codes

    async def remove_app(self, signed_in: SignedIn, app_id: UUID, given: Given) -> None:
        """Remove an app. The recovery codes go with the last second factor.

        Raise ``UnknownFactorError``.
        """
        user_id = signed_in.user.id
        await self._remove(
            signed_in, given, lambda data: data.factors.remove_app(user_id, app_id)
        )

    async def remove_device(
        self, signed_in: SignedIn, device_id: UUID, given: Given
    ) -> None:
        """Remove a device, as ``remove_app`` removes an app."""
        user_id = signed_in.user.id
        await self._remove(
            signed_in,
            given,
            lambda data: data.factors.remove_device(user_id, device_id),
        )

    async def _remove(
        self,
        signed_in: SignedIn,
        given: Given,
        remove: Callable[[Transaction], Awaitable[str | None]],
    ) -> None:
        user = signed_in.user
        stored = await self._proofs.check(user, given)
        async with self._database.transaction() as data:
            await self._proofs.still_holds(data, user, stored)
            name = await remove(data)
            if name is None:
                raise UnknownFactorError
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


def _session_of(signed_in: SignedIn) -> UUID:
    """Return the session that asks, or raise ``FactorRefusedError`` without one.

    What was begun belongs to a session. A token has none.
    """
    if signed_in.session_id is None:
        raise FactorRefusedError("A second factor needs a session. Sign in for it.")
    return signed_in.session_id


async def _new_codes(data: Transaction, seal: Seal, user_id: UUID) -> list[str]:
    codes = [new_recovery_code() for _ in range(RECOVERY_CODES)]
    read = [read_recovery_code(one) or "" for one in codes]
    await data.factors.replace_codes(
        user_id, [hash_of(seal, user_id, one) for one in read]
    )
    return codes


def _refuse(
    name: str, existing: Sequence[CodeApp] | Sequence[Device], kind: str
) -> None:
    """Refuse one more second factor, or a name that another one has."""
    _refuse_too_many(existing, kind)
    if name_key(name) in {name_key(one.name) for one in existing}:
        raise FactorRefusedError(f"One of your {kind} has this name already.")


def _refuse_too_many(existing: Sequence[CodeApp] | Sequence[Device], kind: str) -> None:
    if len(existing) >= _MOST:
        raise FactorRefusedError(f"A user has at most {_MOST} {kind}.")
