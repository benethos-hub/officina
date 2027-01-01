"""Hash passwords and compare them, without holding up the server.

One hash takes 64 MiB of memory and about a tenth of a second on purpose. It runs in
one of two threads. So a flood of attempts takes neither all memory nor the threads that
other work needs. Only so many wait for a thread. The next one is refused at once.
"""

from __future__ import annotations

import asyncio
import secrets
import threading
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

from benethos_officina_server.domain.users.brakes import BusyError

Result = TypeVar("Result")

_AT_ONCE = 2
# With those that wait. The last of them has its turn after about three seconds.
_MOST = 60
_COME_BACK_AFTER = 5
_MEMORY = 64 * 1024  # In KiB.
_PASSES = 2
_SALT_SIZE = 16
_HASH_SIZE = 32

# Without letters and digits that look alike, since a person may type it from paper.
_LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"
_GROUPS = 4
_IN_A_GROUP = 5


def one_time_password() -> str:
    """Make a password that nobody can guess, in groups that are easy to type."""
    return "-".join(
        "".join(secrets.choice(_LETTERS) for _ in range(_IN_A_GROUP))
        for _ in range(_GROUPS)
    )


class Passwords:
    """Works on at most two passwords at a time. The others wait.

    Each method raises ``BusyError`` when too many wait already.
    """

    def __init__(self) -> None:
        # A thread goes on when nobody waits for it any more. A pool counts it still.
        self._threads = ThreadPoolExecutor(_AT_ONCE, "passwords")
        self._places = threading.Semaphore(_MOST)

    async def hash(self, password: str) -> str:
        """Return the text to store. It names the numbers that it was made with."""
        return await self._work(lambda: _hash(password))

    async def matches(self, password: str, stored: str | None) -> bool:
        """Say whether a password is the one behind a stored text.

        Without a stored text the answer is ``False`` and takes as long. So the time
        does not tell whether there is a user with a name.
        """
        return await self._work(lambda: _matches(password, stored))

    async def _work(self, work: Callable[[], Result]) -> Result:
        if not self._places.acquire(blocking=False):
            raise BusyError(_COME_BACK_AFTER)
        done = self._threads.submit(work)
        # A place is free when the thread is done, also when nobody waits any more.
        done.add_done_callback(lambda _: self._places.release())
        return await asyncio.wrap_future(done)


def _hash(password: str) -> str:
    return Argon2id(
        salt=secrets.token_bytes(_SALT_SIZE),
        length=_HASH_SIZE,
        iterations=_PASSES,
        lanes=1,
        memory_cost=_MEMORY,
    ).derive_phc_encoded(_as_bytes(password))


def _matches(password: str, stored: str | None) -> bool:
    if stored is None:
        _hash(password)
        return False
    try:
        Argon2id.verify_phc_encoded(_as_bytes(password), stored)
    except InvalidKey:
        return False
    return True


def _as_bytes(password: str) -> bytes:
    """Two keyboards can write the same letter in two ways. Both give the same bytes."""
    # JSON can carry half of a character. It must not end in an error here.
    return unicodedata.normalize("NFKC", password).encode(errors="surrogatepass")
