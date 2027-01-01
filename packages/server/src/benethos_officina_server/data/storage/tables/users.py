"""The tables of the users."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Table,
    Text,
    Uuid,
)

from benethos_officina_common.users import Happened
from benethos_officina_server.data.storage.tables.columns import one_of, set_by_clock
from benethos_officina_server.data.storage.tables.metadata import metadata


def _of_user(*, primary_key: bool = False) -> Column[UUID]:
    """Name the user who signs in with it. The row goes when the user is removed."""
    key = ForeignKey("users.id", ondelete="CASCADE")
    return Column("user_id", Uuid, key, primary_key=primary_key, nullable=False)


users = Table(
    "users",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("name", Text, nullable=False),
    # The form of the name that is compared. Two users never have the same one.
    Column("name_key", Text, nullable=False, unique=True),
    Column("administrator", Boolean, nullable=False),
    Column("active", Boolean, nullable=False),
    # The hash with the numbers that it was made with.
    Column("password_hash", Text, nullable=False, key="password"),
    Column("one_time_ends_at", DateTime(timezone=True), key="one_time_until"),
    # Missing while the user has a password that somebody else gave.
    Column("password_set_at", DateTime(timezone=True)),
    set_by_clock("created_at"),
    Column("last_sign_in_at", DateTime(timezone=True)),
    # What the agents of the user are to be told.
    Column("text_for_agents", Text, nullable=False, server_default="", key="text"),
    # A password is one that the user set, or one of somebody else that ends.
    CheckConstraint(
        "(one_time_ends_at IS NULL) <> (password_set_at IS NULL)", name="password"
    ),
)


sessions = Table(
    "sessions",
    metadata,
    Column("id", Uuid, primary_key=True),
    _of_user(),
    # The browser holds the secret itself.
    Column("secret_hash", LargeBinary, nullable=False, unique=True),
    Column("browser", Text, nullable=False),
    Column("begun_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True), nullable=False),
    Index(None, "user_id"),
)


# What lets a program in for a user.
tokens = Table(
    "tokens",
    metadata,
    Column("id", Uuid, primary_key=True),
    _of_user(),
    Column("name", Text, nullable=False),
    # The program holds the value itself.
    Column("value_hash", LargeBinary, nullable=False, unique=True),
    Column("made_at", DateTime(timezone=True), nullable=False),
    Column("ends_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Index(None, "user_id"),
)


# The apps of the users that show codes.
code_apps = Table(
    "code_apps",
    metadata,
    Column("id", Uuid, primary_key=True),
    _of_user(),
    Column("name", Text, nullable=False),
    # Sealed with the key of the server.
    Column("sealed_secret", LargeBinary, nullable=False, key="secret"),
    # The step of time whose code was used last. None counts twice.
    Column("last_step", BigInteger, nullable=False),
    Column("added_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Index(None, "user_id"),
)


# The devices of the users that hold a passkey.
passkey_devices = Table(
    "passkey_devices",
    metadata,
    Column("id", Uuid, primary_key=True),
    _of_user(),
    Column("name", Text, nullable=False),
    Column("place", Text, nullable=False),
    Column("credential_id", LargeBinary, nullable=False, unique=True),
    # The public key, in the form of WebAuthn.
    Column("credential", LargeBinary, nullable=False),
    Column("counter", BigInteger, nullable=False),
    Column("added_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Index(None, "user_id"),
)


# Each stands once in place of a second factor. One that was used is removed.
recovery_codes = Table(
    "recovery_codes",
    metadata,
    _of_user(primary_key=True),
    # Made with the key of the server.
    Column("code_hash", LargeBinary, primary_key=True),
)


# What happened to the users. An entry outlasts the user it is about, so none of the two
# ids has to exist.
sign_ins = Table(
    "sign_ins",
    metadata,
    Column(
        "position", BigInteger, Identity(always=True), primary_key=True, key="number"
    ),
    Column("happened_at", DateTime(timezone=True), nullable=False, key="time"),
    one_of("what", Happened, nullable=False, key="kind"),
    Column("address", Text, nullable=False),
    # Missing for a name that nobody has.
    Column("user_id", Uuid),
    # Who did it, when that was somebody else.
    Column("by_user_id", Uuid, key="by_id"),
    # The name of a token or of a device.
    Column("about", Text),
    Index(None, "time"),
    Index(None, "user_id", "number"),
)
