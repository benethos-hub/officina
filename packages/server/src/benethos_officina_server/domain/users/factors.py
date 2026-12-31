"""Check the second factor of a user: a passkey, a code of an app or a recovery code."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from benethos_officina_common.users import Happened, Way
from benethos_officina_server.data.sealing import Seal, SealError
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.users.brakes import CodeBrake
from benethos_officina_server.domain.users.codes import (
    from_text,
    read_recovery_code,
    step_of,
)
from benethos_officina_server.domain.users.passkeys import (
    Answer,
    Options,
    PasskeyRefusedError,
    ask_to_sign,
    read_signed,
)
from benethos_officina_server.domain.users.questions import Questions
from benethos_officina_server.domain.users.record import note
from benethos_officina_server.shared.users import Device


@dataclass(frozen=True)
class Second:
    """What somebody shows as the second factor. It holds one of them."""

    code: str | None = field(default=None, repr=False)
    recovery_code: str | None = field(default=None, repr=False)
    passkey: Answer | None = None


class NoPasskeyError(Exception):
    """The user has no passkey for this place."""


class Factors:
    """The second factors of all users. Without a seal only a passkey can be checked."""

    def __init__(self, database: Database, seal: Seal | None) -> None:
        self._database = database
        self._seal = seal
        self._brake = CodeBrake()
        self._asked = Questions()

    async def has(self, data: Transaction, user_id: UUID) -> bool:
        """Say whether a user has a second factor, also when it cannot be checked."""
        return bool(
            await data.factors.apps_of(user_id)
            or await data.factors.devices_of(user_id)
        )

    async def ways(self, user_id: UUID, place: str) -> tuple[Way, ...]:
        """Return how a user can show the second factor at a place."""
        found = []
        async with self._database.transaction() as data:
            if _at(place, await data.factors.devices_of(user_id)):
                found.append(Way.PASSKEY)
            if self._seal is None:
                return tuple(found)
            if await data.factors.apps_of(user_id):
                found.append(Way.CODE)
            if await data.factors.codes_left(user_id):
                found.append(Way.RECOVERY_CODE)
        return tuple(found)

    async def ask_device(self, user_id: UUID, place: str, asks: UUID) -> Options:
        """Return what a browser asks a device of the user, or ``NoPasskeyError``.

        ``asks`` is the session or the sign-in that the answer has to come with.
        """
        async with self._database.transaction() as data:
            devices = _at(place, await data.factors.devices_of(user_id))
        if not devices:
            raise NoPasskeyError
        asked = ask_to_sign(place, devices)
        self._asked.keep(asks, asked)
        return asked.options

    async def takes(
        self, user_id: UUID, second: Second | None, address: str, asks: UUID | None
    ) -> bool:
        """Say whether a second factor is right, and use it up.

        ``asks`` is the session or the sign-in that it comes with. Raise
        ``TooManyTriesError`` while codes of an app have to wait. A passkey and a
        recovery code do not wait, since nobody can guess one.
        """
        if second is None:
            return False
        if second.passkey is not None:
            return await self._takes_passkey(user_id, second.passkey, asks)
        if self._seal is None:
            return False
        if second.recovery_code is not None:
            return await self._takes_recovery_code(
                self._seal, user_id, second.recovery_code, address
            )
        if second.code is None:
            return False
        with self._brake.trying(user_id) as this_try:
            this_try.right = await self._takes_code(self._seal, user_id, second.code)
        return this_try.right

    async def _takes_passkey(
        self, user_id: UUID, answer: Answer, asks: UUID | None
    ) -> bool:
        asked = None if asks is None else self._asked.take(asks)
        if asked is None:
            return False
        async with self._database.transaction() as data:
            devices = _at(answer.place, await data.factors.devices_of(user_id))
            try:
                device, counter = read_signed(asked, devices, answer)
            except PasskeyRefusedError:
                return False
            # A counter that did not grow shows a copy of the key.
            return await data.factors.use_device(device.id, counter, datetime.now(UTC))

    async def _takes_code(self, seal: Seal, user_id: UUID, code: str) -> bool:
        now = datetime.now(UTC)
        async with self._database.transaction() as data:
            for app in await data.factors.apps_of(user_id):
                try:
                    secret = from_text(seal.open(app.secret, purpose_of(app.id)))
                except SealError:
                    # The key is another one than when the app was added.
                    continue
                step = step_of(secret, code, now, app.last_step)
                if step is not None:
                    return await data.factors.take_step(app.id, step, now)
        return False

    async def _takes_recovery_code(
        self, seal: Seal, user_id: UUID, typed: str, address: str
    ) -> bool:
        code = read_recovery_code(typed)
        if code is None:
            return False
        async with self._database.transaction() as data:
            if not await data.factors.use_code(user_id, hash_of(seal, user_id, code)):
                return False
            await note(data, Happened.RECOVERY_CODE_USED, address, user_id)
        return True

    def forget_wrong_codes(self, user_id: UUID) -> None:
        """Take codes of a user again. Whoever guessed them knew the old password."""
        self._brake.forget(user_id)


def _at(place: str, devices: list[Device]) -> list[Device]:
    return [one for one in devices if one.place == place]


def purpose_of(app_id: UUID) -> str:
    """Return what the secret of an app is sealed for."""
    return f"app {app_id}"


def hash_of(seal: Seal, user_id: UUID, code: str) -> bytes:
    """Hash a recovery code with the key. The database alone does not help to guess."""
    return seal.digest(f"{user_id} {code}", "recovery codes")
