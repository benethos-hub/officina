"""Keep the sign-ins that wait for a second factor.

They are kept in memory and apart from the sessions. So none of them can be taken for a
session. A restart forgets them, and the person begins again.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from benethos_officina_server.domain.users.secrets_kept import hash_of_secret
from benethos_officina_server.shared.users import User

_WITHIN = 5 * 60.0
_MOST_TRIES = 5
_MOST_OF_A_USER = 10
_SECRET_SIZE = 32


class StepOverError(Exception):
    """No sign-in waits for this second factor any more."""


@dataclass
class Waiting:
    """A sign-in whose password was right."""

    user: User
    # The hash of that password. Another one by now ends the sign-in.
    stored: str = field(repr=False)
    until: float
    # What a passkey answers to.
    id: UUID = field(default_factory=uuid4)
    tries: int = 0


class SecondSteps:
    """The sign-ins that wait, each under the hash of its secret."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._waiting: dict[bytes, Waiting] = {}

    def begin(self, user: User, stored: str) -> str:
        """Let a sign-in wait, and return the secret for the browser."""
        now = self._clock()
        self._waiting = {
            of: one for of, one in self._waiting.items() if one.until > now
        }
        own = [of for of, one in self._waiting.items() if one.user.id == user.id]
        for old in own[: max(0, len(own) - _MOST_OF_A_USER + 1)]:
            del self._waiting[old]
        secret = secrets.token_urlsafe(_SECRET_SIZE)
        self._waiting[hash_of_secret(secret)] = Waiting(user, stored, now + _WITHIN)
        return secret

    def find(self, secret: str) -> Waiting | None:
        """Return a sign-in that waits and has a try left."""
        found = self._waiting.get(hash_of_secret(secret))
        if found is None or found.until <= self._clock() or found.tries >= _MOST_TRIES:
            return None
        return found

    def try_once(self, secret: str) -> Waiting:
        """Count a try, or raise ``StepOverError`` when none is left.

        It counts from its begin. So of many at the same time no more are let through.
        """
        found = self.find(secret)
        if found is None:
            raise StepOverError
        found.tries += 1
        return found

    def give_back(self, waiting: Waiting) -> None:
        """Take back a try that was none. A sign-in that ended by now stays so."""
        waiting.tries -= 1

    def end(self, secret: str) -> None:
        self._waiting.pop(hash_of_secret(secret), None)
