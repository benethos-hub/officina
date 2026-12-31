"""The requests for the second factor of the own user."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import TypeAdapter

from benethos_officina_client.connection import Connection, body_of
from benethos_officina_common.users import (
    FirstCode,
    NewApp,
    NewDevice,
    OwnSecondFactor,
    Proof,
    ProofOfAsker,
    RecoveryCodes,
    SecondStep,
    Session,
)

_PATH = "/api/me/second-factor"
_OPTIONS = TypeAdapter(dict[str, Any])


class FactorRequests(Connection):
    """Shows a second factor, and adds and removes one."""

    async def show_second_factor(
        self,
        *,
        code: str | None = None,
        recovery_code: str | None = None,
        passkey: dict[str, Any] | None = None,
    ) -> Session:
        """Take the second step of a sign-in, with one of the three."""
        ways = {"code": code, "recovery_code": recovery_code, "passkey": passkey}
        given = {name: one for name, one in ways.items() if one is not None}
        body = body_of(SecondStep, **given)
        answer = await self._ask("POST", "/api/session/second-factor", body)
        return Session.model_validate_json(answer)

    async def ask_device_for_sign_in(self) -> dict[str, Any]:
        """Return what a device signs for the second step, in the form of WebAuthn."""
        path = "/api/session/second-factor/passkey"
        return _OPTIONS.validate_json(await self._ask("POST", path))

    async def ask_device_for_proof(self) -> dict[str, Any]:
        """Return what a device signs for a proof, in the form of WebAuthn."""
        return _OPTIONS.validate_json(await self._ask("POST", f"{_PATH}/passkey"))

    async def begin_device(self, proof: Proof) -> dict[str, Any]:
        """Return what a device makes a passkey for, in the form of WebAuthn."""
        body = body_of(ProofOfAsker, proof=proof)
        answer = await self._ask("POST", f"{_PATH}/devices/begin", body)
        return _OPTIONS.validate_json(answer)

    async def add_device(self, name: str, passkey: dict[str, Any]) -> RecoveryCodes:
        """Add the device that was asked, with the passkey that it made."""
        body = body_of(NewDevice, name=name, passkey=passkey)
        answer = await self._ask("POST", f"{_PATH}/devices", body)
        return RecoveryCodes.model_validate_json(answer)

    async def remove_device(self, device_id: UUID, proof: Proof) -> None:
        body = body_of(ProofOfAsker, proof=proof)
        await self._ask("DELETE", f"{_PATH}/devices/{device_id}", body)

    async def second_factor(self) -> OwnSecondFactor:
        """Return what the own user has as a second factor."""
        return OwnSecondFactor.model_validate_json(await self._ask("GET", _PATH))

    async def begin_app(self, proof: Proof) -> NewApp:
        """Begin to add an app that shows codes. No later answer holds its secret."""
        body = body_of(ProofOfAsker, proof=proof)
        answer = await self._ask("POST", f"{_PATH}/apps/begin", body)
        return NewApp.model_validate_json(answer)

    async def add_app(self, name: str, code: str) -> RecoveryCodes:
        """Add the app that was begun, with its first code."""
        body = body_of(FirstCode, name=name, code=code)
        answer = await self._ask("POST", f"{_PATH}/apps", body)
        return RecoveryCodes.model_validate_json(answer)

    async def remove_app(self, app_id: UUID, proof: Proof) -> None:
        body = body_of(ProofOfAsker, proof=proof)
        await self._ask("DELETE", f"{_PATH}/apps/{app_id}", body)

    async def make_recovery_codes(self, proof: Proof) -> RecoveryCodes:
        """Make recovery codes in place of the old ones."""
        body = body_of(ProofOfAsker, proof=proof)
        answer = await self._ask("POST", f"{_PATH}/recovery-codes", body)
        return RecoveryCodes.model_validate_json(answer)
