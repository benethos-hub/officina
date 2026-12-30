"""Users and the sign-in, as the API sends them."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, SecretStr

# A password counts in characters of Unicode.
SHORTEST_PASSWORD = 15
LONGEST_PASSWORD = 256

# The client has to send it. In every other form it stays hidden.
_AsText = PlainSerializer(SecretStr.get_secret_value, when_used="json")
GivenPassword = Annotated[
    SecretStr, Field(min_length=1, max_length=LONGEST_PASSWORD), _AsText
]
ChosenPassword = Annotated[
    SecretStr,
    Field(min_length=SHORTEST_PASSWORD, max_length=LONGEST_PASSWORD),
    _AsText,
]


class SignInWithPassword(BaseModel):
    """The name and the password of a user."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: Annotated[str, Field(min_length=1, max_length=200)]
    password: GivenPassword


class Proof(BaseModel):
    """Shows once more who asks, for a request whose effect outlasts the session."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    password: GivenPassword


class PasswordChange(BaseModel):
    """A new password for the own user.

    ``proof`` holds the one until now. It is left out after a sign-in with a one-time
    password.
    """

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    proof: Proof | None = None
    new_password: ChosenPassword


class Token(BaseModel):
    """What lets a program in for a user. Its value is not part of it."""

    id: UUID
    name: str
    ends: datetime
    # Missing until a program came with it.
    last_used: datetime | None


class TokenList(BaseModel):
    """The tokens of the own user, the newest first, also those that ended."""

    tokens: list[Token]


class NewToken(BaseModel):
    """A token that is to be made for the own user."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: Annotated[str, Field(min_length=1, max_length=200)]
    # After how many days it ends.
    days: Annotated[int, Field(ge=1, le=365)]
    proof: Proof


class MadeToken(BaseModel):
    """A token that was made just now."""

    token: Token
    # A program sends it. No other answer holds it.
    value: str


class SignedInUser(BaseModel):
    id: UUID
    name: str
    administrator: bool


class Session(BaseModel):
    """Who is signed in.

    With ``password_due`` the user came with a one-time password. Nothing else opens
    before there is a new one.
    """

    state: Literal["nobody", "password_due", "signed_in"]
    user: SignedInUser | None
    # Without any user a command at the server makes the first one.
    users_exist: bool
    # Whether the other paths ask for a user. This goes away when all of them do.
    required: bool
