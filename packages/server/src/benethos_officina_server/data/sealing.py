"""Encrypt what is stored so that the database alone does not give it away."""

from __future__ import annotations

import re
import secrets
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_KEY = re.compile("[0-9a-fA-F]{64}")
_NONCE_SIZE = 12


class KeyFileError(Exception):
    """The file with the key cannot be used. The text holds nothing of the key."""


class SealError(Exception):
    """A text was sealed with another key or for something else."""


class Seal:
    """Seals and opens texts with one key of 32 bytes, with AES-GCM."""

    def __init__(self, key: bytes) -> None:
        self._cipher = AESGCM(key)

    def close(self, text: str, purpose: str) -> bytes:
        """Encrypt a text. It opens for the same purpose alone."""
        nonce = secrets.token_bytes(_NONCE_SIZE)
        return nonce + self._cipher.encrypt(nonce, text.encode(), purpose.encode())

    def open(self, sealed: bytes, purpose: str) -> str:
        """Return the text, or raise ``SealError``."""
        nonce, encrypted = sealed[:_NONCE_SIZE], sealed[_NONCE_SIZE:]
        try:
            return self._cipher.decrypt(nonce, encrypted, purpose.encode()).decode()
        except (InvalidTag, ValueError):
            raise SealError("the sealed text does not open") from None


def read_seal(file: Path) -> Seal:
    """Read the key from a file that holds it as 64 hexadecimal digits.

    Raise ``KeyFileError``.
    """
    try:
        text = file.read_text(encoding="ascii").strip()
    except OSError as error:
        raise KeyFileError(
            f"The key file {file} cannot be read: {type(error).__name__}."
        ) from None
    except UnicodeDecodeError:
        text = ""
    if not _KEY.fullmatch(text):
        raise KeyFileError(f"The key file {file} does not hold 64 hexadecimal digits.")
    return Seal(bytes.fromhex(text))
