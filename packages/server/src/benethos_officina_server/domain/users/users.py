"""Make users and give them one-time passwords."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.users.passwords import (
    Passwords,
    one_time_password,
)

MAX_NAME = 60
_ONE_TIME_HOLDS = timedelta(days=7)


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
        """Make a user with the mark of an administrator.

        Raise ``UserRefusedError`` when the name is taken or is not one.
        """
        made = _one_time(_checked(name))
        hashed = await self._passwords.hash(made.password)
        async with self._database.transaction() as data:
            added = await data.users.add(
                uuid4(),
                made.name,
                name_key(made.name),
                hashed,
                made.holds_until,
                administrator=True,
            )
        if not added:
            raise UserRefusedError("There is a user with this name already.")
        return made

    async def give_one_time_password(self, name: str) -> OneTimePassword:
        """Put a one-time password in place of the password of a user.

        The sessions of the user end.

        Raise ``UserRefusedError`` when there is no such user or it is switched off.
        """
        given = _one_time(name)
        hashed = await self._passwords.hash(given.password)
        async with self._database.transaction() as data:
            user = await data.users.lock(name_key(name))
            if user is None:
                raise UserRefusedError("There is no user with this name.")
            if not user.active:
                raise UserRefusedError("This user is switched off.")
            await data.users.give_password(user.id, hashed, given.holds_until)
            await data.sessions.end_of_user(user.id)
        return OneTimePassword(user.name, given.password, given.holds_until)


def _one_time(name: str) -> OneTimePassword:
    holds_until = datetime.now(UTC) + _ONE_TIME_HOLDS
    return OneTimePassword(name, one_time_password(), holds_until)


def name_key(name: str) -> str:
    """Return the form of a name that is compared.

    Upper and lower case make no second name, and neither does another way to store the
    same letter or a space around it.
    """
    folded = unicodedata.normalize("NFKC", name.strip()).casefold()
    return unicodedata.normalize("NFKC", folded)


def _checked(name: str) -> str:
    """Return a name as it is stored, or raise ``UserRefusedError``."""
    name = unicodedata.normalize("NFC", name.strip())
    if not name:
        raise UserRefusedError("A user needs a name.")
    if len(name) > MAX_NAME:
        raise UserRefusedError(f"The name of a user has at most {MAX_NAME} characters.")
    # That covers a line break and every character that nobody sees.
    if not name.isprintable():
        raise UserRefusedError(
            "The name of a user holds a character that is not shown."
        )
    return name
