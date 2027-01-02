"""Make users and give them one-time passwords, for the commands of the server.

The text that a user writes for their own agents is here as well.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from benethos_officina_common.users import Happened, Role
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.users.names import checked_name, name_key
from benethos_officina_server.domain.users.passwords import (
    Passwords,
    one_time_password,
)
from benethos_officina_server.domain.users.record import AT_THE_SERVER, note
from benethos_officina_server.shared.users import User

_ONE_TIME_HOLDS = timedelta(days=7)
TAKEN = "There is a user with this name already."


class UserRefusedError(Exception):
    """A user cannot be made or changed. The text says why to a person."""


@dataclass(frozen=True)
class OneTimePassword:
    """A password that somebody else hands to a user. Nothing keeps it."""

    # The name as it is stored.
    name: str
    password: str = field(repr=False)
    holds_until: datetime


class Users:
    """The users. Whoever calls this has to know that it is allowed."""

    def __init__(self, database: Database, passwords: Passwords) -> None:
        self._database = database
        self._passwords = passwords

    async def create_administrator(self, name: str) -> OneTimePassword:
        """Make a user with the role of an administrator.

        Raise ``UserRefusedError`` when the name is taken, or ``NameRefusedError``.
        """
        made = one_time(checked_name(name, "a user"))
        hashed = await self._passwords.hash(made.password)
        async with self._database.transaction() as data:
            await add_user(data, made, hashed, AT_THE_SERVER, role=Role.ADMINISTRATOR)
        return made

    async def text_of(self, user_id: UUID) -> str:
        """Return what the agents of a user are to be told."""
        async with self._database.transaction() as data:
            return await data.users.text_of(user_id) or ""

    async def active(self) -> list[User]:
        """Return the active users, for a user who chooses one of them."""
        async with self._database.transaction() as data:
            return await data.users.active()

    async def write_text(self, user_id: UUID, text: str) -> None:
        """Store what the agents of a user are to be told."""
        async with self._database.transaction() as data:
            await data.users.write_text(user_id, text)

    async def give_one_time_password(self, name: str) -> OneTimePassword:
        """Put a one-time password in place of the password of a user.

        The sessions and the tokens of the user end, since somebody else can have them.

        Raise ``UserRefusedError`` when there is no such user or it is switched off.
        """
        given = one_time(name)
        hashed = await self._passwords.hash(given.password)
        async with self._database.transaction() as data:
            user = await data.users.lock(name_key(name))
            if user is None:
                raise UserRefusedError("There is no user with this name.")
            await replace_password(data, user, given, hashed, AT_THE_SERVER)
        return OneTimePassword(user.name, given.password, given.holds_until)

    async def reset_second_factor(self, name: str) -> str:
        """Take every second factor of a user away, and return the name of the user.

        The sessions and the tokens of the user end. Raise ``UserRefusedError`` when
        there is none.
        """
        async with self._database.transaction() as data:
            user = await data.users.lock(name_key(name))
            if user is None:
                raise UserRefusedError("There is no user with this name.")
            await take_factors(data, user.id, AT_THE_SERVER)
        return user.name


# A command and an administrator do the three below. Each of them runs in the
# transaction of the caller, who looks first whether it is allowed. ``by`` is the
# administrator, and it is missing for a command.


async def add_user(
    data: Transaction,
    made: OneTimePassword,
    hashed: str,
    address: str,
    *,
    role: Role,
    by: UUID | None = None,
) -> User:
    """Add a user with a one-time password.

    Raise ``UserRefusedError`` when the name is taken.
    """
    user = await data.users.add(
        uuid4(),
        made.name,
        name_key(made.name),
        hashed,
        made.holds_until,
        role=role,
    )
    if user is None:
        raise UserRefusedError(TAKEN)
    await note(data, Happened.USER_MADE, address, user.id, by=by)
    return user


async def replace_password(
    data: Transaction,
    user: User,
    made: OneTimePassword,
    hashed: str,
    address: str,
    *,
    by: UUID | None = None,
) -> None:
    """Put a one-time password in place of the password of a user who is locked.

    Raise ``UserRefusedError`` when the user is switched off.
    """
    if not user.active:
        raise UserRefusedError("This user is switched off.")
    await data.users.give_password(user.id, hashed, made.holds_until, None)
    await end_all(data, user.id)
    await note(data, Happened.ONE_TIME_PASSWORD_GIVEN, address, user.id, by=by)


async def take_factors(
    data: Transaction, user_id: UUID, address: str, *, by: UUID | None = None
) -> None:
    """Take every second factor of a user away."""
    await data.factors.remove_all(user_id)
    await end_all(data, user_id)
    await note(data, Happened.FACTORS_TAKEN_AWAY, address, user_id, by=by)


async def end_all(data: Transaction, user_id: UUID) -> None:
    """End every session and every token of a user."""
    await data.sessions.end_of_user(user_id)
    await data.tokens.end_of_user(user_id)


def one_time(name: str) -> OneTimePassword:
    """Return a new one-time password for a user."""
    holds_until = datetime.now(UTC) + _ONE_TIME_HOLDS
    return OneTimePassword(name, one_time_password(), holds_until)
