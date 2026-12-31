"""Ask once more who it is, before something that outlasts the session.

So somebody who took over an open session cannot make a lasting way in from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.users.brakes import Brakes
from benethos_officina_server.domain.users.factors import Factors, Second
from benethos_officina_server.domain.users.names import name_key
from benethos_officina_server.domain.users.passwords import Passwords
from benethos_officina_server.domain.users.record import note_refused
from benethos_officina_server.shared.users import User


class ProofRefusedError(Exception):
    """A proof does not hold. It never says which part of it was wrong."""

    def __init__(self, *, with_a_factor: bool = False) -> None:
        super().__init__()
        # Whether the user has a second factor, which the proof holds too then.
        self.with_a_factor = with_a_factor


@dataclass(frozen=True)
class Given:
    """What came with a request to show who it is, and the address it came from."""

    address: str
    password: str | None = field(default=None, repr=False)
    second: Second | None = None
    # The session that the request came with. A passkey answers to it.
    session_id: UUID | None = None


class Proofs:
    """Checks a proof: the password, and the second factor of a user who has one.

    A wrong one counts like a wrong sign-in.
    """

    def __init__(
        self,
        database: Database,
        passwords: Passwords,
        brakes: Brakes,
        factors: Factors,
    ) -> None:
        self._database = database
        self._passwords = passwords
        self._brakes = brakes
        self._factors = factors

    async def check(self, user: User, given: Given) -> str:
        """Return the hash of the password that was right.

        Raise ``ProofRefusedError`` or ``TooManyTriesError``.
        """
        key = name_key(user.name)
        with self._brakes.trying(given.address, key) as this_try:
            async with self._database.transaction() as data:
                stored = await data.users.password_of(key)
                needs_a_factor = await self._factors.has(data, user.id)
            if (
                stored is not None
                and given.password is not None
                and await self._passwords.matches(given.password, stored)
                # Only a right password uses up a code.
                and (not needs_a_factor or await self._takes_factor(user, given))
            ):
                this_try.right = True
                return stored
        await note_refused(self._database, key, given.address)
        raise ProofRefusedError(with_a_factor=needs_a_factor)

    async def _takes_factor(self, user: User, given: Given) -> bool:
        return await self._factors.takes(
            user.id, given.second, given.address, given.session_id
        )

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
