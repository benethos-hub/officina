"""Users and the sign-in, as the API sends them."""

from __future__ import annotations

import json
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    SecretStr,
    model_validator,
)

from benethos_officina_common.texts import Name, OwnText

# The name of a user or of a token, as somebody typed it.
GivenName = Annotated[Name, Field(min_length=1)]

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

    name: GivenName
    password: GivenPassword


class Way(StrEnum):
    """A way to show the second factor."""

    PASSKEY = "passkey"
    CODE = "code"
    RECOVERY_CODE = "recovery_code"


# Spaces and dashes in it make no difference.
GivenCode = Annotated[SecretStr, Field(min_length=1, max_length=40), _AsText]


# What a browser gives of a device, in the form of WebAuthn.
MAX_PASSKEY = 16_000


def _not_too_long(given: dict[str, Any]) -> dict[str, Any]:
    if len(json.dumps(given)) > MAX_PASSKEY:
        raise ValueError("the answer of the device is too long")
    return given


GivenPasskey = Annotated[dict[str, Any], AfterValidator(_not_too_long)]


class SecondFactor(BaseModel):
    """What shows the second factor of a user. It holds one of them at most."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    # What an app shows.
    code: GivenCode | None = None
    recovery_code: GivenCode | None = None
    # What a device answered to the newest question.
    passkey: GivenPasskey | None = None

    @model_validator(mode="after")
    def _one_at_most(self) -> Self:
        if self.how_many() > 1:
            raise ValueError("a request holds one second factor")
        return self

    def how_many(self) -> int:
        """Return how many second factors this holds."""
        given = (self.code, self.recovery_code, self.passkey)
        return sum(one is not None for one in given)


class SecondStep(SecondFactor):
    """The second step of a sign-in."""

    @model_validator(mode="after")
    def _one(self) -> Self:
        if self.how_many() == 0:
            raise ValueError("a second factor is missing")
        return self


class Proof(SecondFactor):
    """Shows once more who asks, for a request whose effect outlasts the session.

    A user with a second factor shows that too.
    """

    password: GivenPassword


class ProofOfAsker(BaseModel):
    """What a request holds that needs a proof and nothing else."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    proof: Proof


class UserRemoval(ProofOfAsker):
    """What removes a user for good."""

    # The id of the active user who gets the projects of the removed one. It is needed
    # when there are any.
    next_owner: UUID | None = None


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

    name: GivenName
    # After how many days it ends.
    days: Annotated[int, Field(ge=1, le=365)]
    proof: Proof


class MadeToken(BaseModel):
    """A token that was made just now."""

    token: Token
    # A program sends it. No other answer holds it.
    value: str


class Role(StrEnum):
    """What a user may do. Each user has one role."""

    ADMINISTRATOR = "administrator"
    USER = "user"


class Access(StrEnum):
    """What the owner of a project or a chat gives to another user."""

    READ = "read"
    # It holds the first one.
    WRITE = "write"


class OwnAccess(StrEnum):
    """What the one who asks has at a project or a chat."""

    # It is theirs.
    OWNER = "owner"
    # Its owner gave it to them.
    WRITE = "write"
    READ = "read"


class SignedInUser(BaseModel):
    id: UUID
    name: str
    role: Role


class Session(BaseModel):
    """Who is signed in.

    With ``second_factor_due`` the password was right, and the second step is missing.
    With ``password_due`` the user came with a one-time password. Nothing else opens
    before the one or the other.
    """

    state: Literal["nobody", "second_factor_due", "password_due", "signed_in"]
    # How the user can show the second factor, while that is due.
    ways: list[Way]
    user: SignedInUser | None
    # Without any user a command at the server makes the first one.
    users_exist: bool


class OwnUser(SignedInUser):
    """The own user."""

    # What the own agents are to be told.
    text: str
    # Missing with a password that somebody else gave.
    password_set_at: datetime | None


class OwnUserChange(BaseModel):
    """What users change of themselves."""

    model_config = ConfigDict(extra="forbid")

    text: OwnText


class OwnSession(BaseModel):
    """A place where the own user is signed in."""

    id: UUID
    # What the browser says of itself. It can be empty.
    browser: str
    began: datetime
    last_used: datetime
    # The request came with this one.
    own: bool


class OwnSessionList(BaseModel):
    """The sessions of the own user, the one that was used last first."""

    sessions: list[OwnSession]


class Factor(BaseModel):
    """A second factor of the own user."""

    id: UUID
    name: str
    added: datetime
    last_used: datetime | None


class OwnSecondFactor(BaseModel):
    """What the own user has as a second factor."""

    # Each holds a passkey.
    devices: list[Factor]
    # Each shows codes.
    apps: list[Factor]
    recovery_codes_left: int
    # Whether the server has the key that it needs to keep one.
    possible: bool


class NewApp(BaseModel):
    """What an app needs to show codes. No other answer holds it."""

    # As a person types it.
    secret: str
    # A picture for the camera, as an address that holds the picture itself.
    picture: str


class FirstCode(BaseModel):
    """The first code of an app that is being added. The app is stored with it."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: GivenName
    code: GivenCode


class NewDevice(BaseModel):
    """A device that is being added, with the passkey that it made."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: GivenName
    passkey: GivenPasskey


class RecoveryCodes(BaseModel):
    """Codes that each stand in for the second factor once. No other answer holds them.

    They are missing when the user has some already.
    """

    codes: list[str] | None


class Account(SignedInUser):
    """A user, as an administrator sees them."""

    # With ``password_due`` the user has a one-time password and chose none so far.
    state: Literal["active", "password_due", "switched_off"]
    # Until when the one-time password holds. It is over once somebody came with it.
    one_time_until: datetime | None
    # When the user chose the password. Missing with one that somebody else gave.
    password_set_at: datetime | None
    last_sign_in: datetime | None
    # How many are open.
    sessions: int
    # The names of those that did not end yet.
    tokens: list[str]
    # The names of the second factors.
    second_factors: list[str]
    # How many the user owns, those in the archive included.
    projects: int


class AccountList(BaseModel):
    """Every user, in the order of their names."""

    users: list[Account]


class ActiveUser(BaseModel):
    """A user who is not switched off, as every other user sees them."""

    id: UUID
    name: str


class ActiveUserList(BaseModel):
    """The active users, in the order of their names."""

    users: list[ActiveUser]


class NewUser(BaseModel):
    """A user that is to be made."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: GivenName
    role: Role = Role.USER
    # That of the administrator who makes the user.
    proof: Proof


class OneTimePassword(BaseModel):
    """A password for another user, who has to choose one of their own with it."""

    # No other answer holds it.
    password: str
    until: datetime


class MadeUser(OneTimePassword):
    """A user that was made just now, with the password to hand on."""

    user: Account


class UserChange(BaseModel):
    """One change of a user: another name, another role, or whether they can sign in.

    What opens a way in, or changes one, needs the proof of the administrator who does
    it. That is all but switching off.
    """

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: GivenName | None = None
    role: Role | None = None
    switched_off: bool | None = None
    proof: Proof | None = None

    @model_validator(mode="after")
    def _one_change(self) -> Self:
        changes = (self.name, self.role, self.switched_off)
        if sum(one is not None for one in changes) != 1:
            raise ValueError("a request holds one change")
        if (self.switched_off is True) != (self.proof is None):
            raise ValueError("switching off takes no proof, every other change does")
        return self


class Happened(StrEnum):
    """What can happen to a user."""

    SIGNED_IN = "signed_in"
    REFUSED = "refused"
    PASSWORD_CHANGED = "password_changed"
    ONE_TIME_PASSWORD_GIVEN = "one_time_password_given"
    FACTOR_ADDED = "factor_added"
    FACTOR_REMOVED = "factor_removed"
    FACTORS_TAKEN_AWAY = "factors_taken_away"
    RECOVERY_CODE_USED = "recovery_code_used"
    RECOVERY_CODES_MADE = "recovery_codes_made"
    TOKEN_MADE = "token_made"
    TOKEN_REMOVED = "token_removed"
    USER_MADE = "user_made"
    RENAMED = "renamed"
    MADE_ADMINISTRATOR = "made_administrator"
    REMOVED_AS_ADMINISTRATOR = "removed_as_administrator"
    SWITCHED_OFF = "switched_off"
    SWITCHED_ON = "switched_on"
    SESSIONS_ENDED = "sessions_ended"
    TOKENS_ENDED = "tokens_ended"
    USER_REMOVED = "user_removed"


class NamedUser(BaseModel):
    """A user in the record. The name is missing once the user is removed."""

    id: UUID
    name: str | None


class SignInEntry(BaseModel):
    """One thing that happened to a user."""

    number: int
    time: datetime
    kind: Happened
    # Missing for a name that nobody has.
    user: NamedUser | None
    # Who did it, when that was somebody else.
    by: NamedUser | None
    # Where the request came from.
    address: str
    # The name of a token or of a device.
    about: str | None


class SignInPage(BaseModel):
    """Some of the record, the newest first."""

    entries: list[SignInEntry]
    # Whether older ones follow. The number of the last one here asks for them.
    older: bool
    total: int


EntriesInPage = Annotated[int, Field(ge=1, le=500)]
