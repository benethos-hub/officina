"""A user, as it is stored."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from benethos_officina_common.users import Access, Happened, Role


@dataclass(frozen=True)
class User:
    """Somebody who signs in. The password is never read with it."""

    id: UUID
    name: str
    role: Role
    # One that is switched off cannot sign in.
    active: bool
    # Until when a one-time password holds. It is over once somebody signed in with it.
    # Missing with a password of the own choice.
    one_time_until: datetime | None
    # When the user chose the password. Missing with one that somebody else gave.
    password_set_at: datetime | None
    created_at: datetime
    last_sign_in_at: datetime | None


@dataclass(frozen=True)
class Session:
    """What lasts from a sign-in to its end. Its secret is never read with it."""

    id: UUID
    user_id: UUID
    # What the browser said of itself.
    browser: str
    begun_at: datetime
    used_at: datetime


@dataclass(frozen=True)
class Token:
    """Lets a program in for a user. Its value is never read with it."""

    id: UUID
    user_id: UUID
    name: str
    made_at: datetime
    ends_at: datetime
    used_at: datetime | None


@dataclass(frozen=True)
class Named:
    """A user in the record. The name is missing once the user is removed."""

    id: UUID
    name: str | None


@dataclass(frozen=True)
class Member:
    """A user to whom the owner of a project or a chat gave access."""

    user_id: UUID
    name: str
    access: Access
    # When the user first got access.
    shared_at: datetime


@dataclass(frozen=True)
class SignInEntry:
    """One thing that happened to a user."""

    number: int
    time: datetime
    kind: Happened
    # Missing for a name that nobody has.
    user: Named | None
    # Who did it, when that was somebody else.
    by: Named | None
    address: str
    # The name of a token or of a device.
    about: str | None


@dataclass(frozen=True)
class CodeApp:
    """An app of a user that shows codes. Its secret is sealed."""

    id: UUID
    name: str
    secret: bytes = field(repr=False)
    # The step of time whose code was used last.
    last_step: int
    added_at: datetime
    used_at: datetime | None


@dataclass(frozen=True)
class Device:
    """A device of a user with a passkey. The server has its public key alone."""

    id: UUID
    name: str
    # The name of the server in the address. The passkey works there alone.
    place: str
    credential_id: bytes
    credential: bytes = field(repr=False)
    # How often it signed, as it says itself. Some devices always say 0.
    counter: int
    added_at: datetime
    used_at: datetime | None
