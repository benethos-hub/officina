"""Who is signed in, and how a sign-in goes on."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from benethos_officina_common.users import Way
from benethos_officina_server.shared.users import User


@dataclass(frozen=True)
class SignedIn:
    """A user, and the session that a request came with."""

    # Missing for a program that came with a token.
    session_id: UUID | None
    user: User
    # The user came with a one-time password and has to choose one of their own.
    password_due: bool


@dataclass(frozen=True)
class NewSession:
    """A session that begins. The secret goes to the browser and is not kept."""

    secret: str = field(repr=False)
    signed_in: SignedIn


@dataclass(frozen=True)
class FirstStep:
    """The password was right, and the second factor is missing. It lets in nowhere."""

    secret: str = field(repr=False)
    user: User
    ways: tuple[Way, ...]
