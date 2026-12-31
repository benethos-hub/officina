"""How the server keeps a secret that it made itself."""

from __future__ import annotations

import hashlib


def hash_of_secret(secret: str) -> bytes:
    """Return what the server keeps of a secret.

    The secret is random and long. It needs no slow hash, as a password does.
    """
    return hashlib.sha256(secret.encode()).digest()
