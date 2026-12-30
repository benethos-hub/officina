"""Ask once more who it is, before something that outlasts the session.

So somebody who took over an open session cannot make a lasting way in from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.users.brakes import Brakes
from benethos_officina_server.domain.users.names import name_key
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.record import note_refused
from benethos_officina_server.shared.users import User


class ProofRefusedError(Exception):
    """A proof does not hold. It never says which part of it was wrong."""


@dataclass(frozen=True)
class Given:
    """What came with a request to show who it is, and the address it came from."""

    address: str
    password: str | None = field(default=None, repr=False)


class Proofs:
    """Checks a proof. A wrong one counts like a wrong sign-in."""

    def __init__(
        self, database: Database, passwords: Passwords, brakes: Brakes
    ) -> None:
        self._database = database
        self._passwords = passwords
        self._brakes = brakes

    async def check(self, user: User, given: Given) -> str:
        """Return the hash of the password that was right.

        Raise ``ProofRefusedError`` or ``TooManyTriesError``.
        """
        key = name_key(user.name)
        with self._brakes.trying(given.address, key) as this_try:
            async with self._database.transaction() as data:
                stored = await data.users.password_of(key)
            if (
                stored is not None
                and given.password is not None
                and await self._passwords.matches(given.password, stored)
            ):
                this_try.right = True
                return stored
        await note_refused(self._database, key, given.address)
        raise ProofRefusedError

    async def still_holds(self, data: Transaction, user: User, stored: str) -> None:
        """Hold back other writers of a user whose proof was right a moment ago.

        Checking took a while. Raise ``ProofRefusedError`` when somebody switched the
        user off, removed them or gave them another password by now.
        """
        found = await data.users.lock(name_key(user.name))
        if (
            found is None
            or not found.active
            or await data.users.password_of(name_key(user.name)) != stored
        ):
            raise ProofRefusedError
