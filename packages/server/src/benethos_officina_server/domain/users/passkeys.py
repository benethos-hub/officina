"""Ask a device for a passkey, and check what it answers, as WebAuthn says.

A device makes a pair of keys for one place, which is the name of the server in the
address of the page. The server keeps the public key. The device signs a challenge with
the other one, after it checked its user. The library ``fido2`` is used here alone.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from fido2.rpid import verify_rp_id
from fido2.server import Fido2Server, reject_cross_origin
from fido2.webauthn import (
    AttestedCredentialData,
    AuthenticationResponse,
    PublicKeyCredentialDescriptor,
    PublicKeyCredentialRpEntity,
    PublicKeyCredentialType,
    PublicKeyCredentialUserEntity,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from benethos_officina_server.shared.users import Device

_NAME = "Officina"
# What an answer that is broken raises inside of the library.
_BROKEN = (
    ValueError,
    LookupError,
    TypeError,
    AttributeError,
    OverflowError,
    # Lists in lists, a thousand deep.
    RecursionError,
    struct.error,
)
# It writes the id of every passkey that is used.
logging.getLogger("fido2").setLevel(logging.WARNING)

# What a browser takes to ask a device.
Options = dict[str, Any]


class PasskeyRefusedError(Exception):
    """An answer proves nothing. It does not say why."""


@dataclass(frozen=True)
class Answer:
    """What a device answered, and the page that it has to answer for."""

    # The name of the server in the address, and the origin of its page. The library
    # alone would take a page at another port, or at a name below this one.
    place: str
    origin: str
    given: Mapping[str, Any] = field(repr=False)


@dataclass(frozen=True)
class Asked:
    """What was asked of a device. The answer has to fit to it."""

    options: Options
    state: Mapping[str, Any]


@dataclass(frozen=True)
class NewPasskey:
    """What a device made: the id of the passkey, and its public key."""

    credential_id: bytes
    credential: bytes
    counter: int


def takes_passkeys(place: str) -> bool:
    """Say whether browsers make a passkey for a place. None take numbers."""
    try:
        ipaddress.ip_address(place.strip("[]"))
    except ValueError:
        return bool(place)
    return False


def ask_to_make(
    place: str, user_id: UUID, name: str, existing: Sequence[Device]
) -> Asked:
    """Ask for a new passkey. A device that has one of ``existing`` makes none."""
    # The device keeps it. So it is no name that somebody typed.
    handle = hashlib.sha256(user_id.bytes).digest()
    options, state = _server(place).register_begin(
        PublicKeyCredentialUserEntity(name=name, id=handle, display_name=name),
        credentials=[_describe(one) for one in existing],
        resident_key_requirement=ResidentKeyRequirement.PREFERRED,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    return Asked(dict(options)["publicKey"], state)


def read_new(asked: Asked, answer: Answer) -> NewPasskey:
    """Return the passkey that was made, or raise ``PasskeyRefusedError``."""
    try:
        made = _server(answer.place, answer.origin).register_complete(
            asked.state, answer.given
        )
    except _BROKEN:
        raise PasskeyRefusedError from None
    if made.credential_data is None:
        raise PasskeyRefusedError
    data = made.credential_data
    return NewPasskey(data.credential_id, bytes(data), made.counter)


def ask_to_sign(place: str, devices: Sequence[Device]) -> Asked:
    """Ask for an answer of one of the devices."""
    options, state = _server(place).authenticate_begin(
        [_describe(one) for one in devices],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    return Asked(dict(options)["publicKey"], state)


def read_signed(
    asked: Asked, devices: Sequence[Device], answer: Answer
) -> tuple[Device, int]:
    """Return the device that signed, and its counter.

    The caller has to see that the counter grew. Raise ``PasskeyRefusedError``.
    """
    known = {one.credential_id: one for one in devices}
    try:
        used = _server(answer.place, answer.origin).authenticate_complete(
            asked.state,
            [AttestedCredentialData(one.credential) for one in devices],
            answer.given,
        )
        read = AuthenticationResponse.from_dict(answer.given)
        return known[used.credential_id], read.response.authenticator_data.counter
    except _BROKEN:
        raise PasskeyRefusedError from None


def _server(place: str, origin: str | None = None) -> Fido2Server:
    def is_the_page(named: str) -> bool:
        return named == origin and verify_rp_id(place, named)

    return Fido2Server(
        PublicKeyCredentialRpEntity(name=_NAME, id=place),
        verify_origin=is_the_page,
        # A frame inside the page of another site is refused.
        verify_top_origin=reject_cross_origin,
    )


def _describe(device: Device) -> PublicKeyCredentialDescriptor:
    return PublicKeyCredentialDescriptor(
        type=PublicKeyCredentialType.PUBLIC_KEY, id=device.credential_id
    )
