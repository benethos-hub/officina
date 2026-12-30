"""The codes that an app shows, and the recovery codes.

An app and the server make the same code from a secret and the time, as RFC 6238 says.
"""

from __future__ import annotations

import base64
import hmac
import secrets
from datetime import datetime

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP

_ISSUER = "Officina"
_SECRET_SIZE = 20
_DIGITS = 6
_SECONDS = 30

RECOVERY_CODES = 10
# No I, L, O and U. So nothing is taken for another character.
_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_READ_AS = str.maketrans({"I": "1", "L": "1", "O": "0"})
_GROUP = 5
_LENGTH = 3 * _GROUP


def new_secret() -> bytes:
    """Return a secret for an app."""
    return secrets.token_bytes(_SECRET_SIZE)


def as_text(secret: bytes) -> str:
    """Write the secret of an app as a person types it."""
    return base64.b32encode(secret).decode()


def from_text(text: str) -> bytes:
    return base64.b32decode(text)


def address_for_app(secret: bytes, name: str) -> str:
    """Return the address that an app reads from the picture."""
    return _maker(secret).get_provisioning_uri(name, _ISSUER)


def step_of(secret: bytes, code: str, now: datetime, after: int = -1) -> int | None:
    """Return the step of time that a code belongs to, or ``None`` when it is wrong.

    The step before and the one after count too, since clocks differ. A step up to
    ``after`` was used already.
    """
    typed = "".join(code.split())
    if len(typed) != _DIGITS or not (typed.isascii() and typed.isdigit()):
        return None
    current = int(now.timestamp()) // _SECONDS
    for step in (current, current - 1, current + 1):
        if step <= after:
            continue
        right = _maker(secret).generate(step * _SECONDS)
        if hmac.compare_digest(right, typed.encode()):
            return step
    return None


def _maker(secret: bytes) -> TOTP:
    # Apps know no other hash for sure. Its weakness does not matter for a code.
    return TOTP(secret, _DIGITS, SHA1(), _SECONDS)


def new_recovery_code() -> str:
    """Return fifteen characters in three groups. They hold 75 random bits."""
    text = "".join(secrets.choice(_ALPHABET) for _ in range(_LENGTH))
    return "-".join(text[at : at + _GROUP] for at in range(0, _LENGTH, _GROUP))


def read_recovery_code(typed: str) -> str | None:
    """Return a recovery code in the form that is hashed, or ``None`` when it is none.

    Upper and lower case, spaces and dashes make no difference.
    """
    text = "".join(typed.split()).replace("-", "").upper().translate(_READ_AS)
    if len(text) != _LENGTH or not set(text) <= set(_ALPHABET):
        return None
    return text
