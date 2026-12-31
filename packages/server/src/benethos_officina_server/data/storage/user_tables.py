"""The tables of the users. They belong to those in ``tables``."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Table,
    Text,
    Uuid,
    func,
)

from benethos_officina_server.data.storage.tables import metadata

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
    Column("password", Text, nullable=False),
    Column("one_time_until", DateTime(timezone=True)),
    # Missing while the user has a password that somebody else gave.
    Column("password_set_at", DateTime(timezone=True)),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("last_sign_in_at", DateTime(timezone=True)),
    # What the agents of the user are to be told.
    Column("text", Text, nullable=False, server_default=""),
)

sessions = Table(
    "sessions",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "user_id", Uuid, ForeignKey("users.id", name="sessions_user"), nullable=False
    ),
    # The browser holds the secret itself.
    Column("secret_hash", LargeBinary, nullable=False, unique=True),
    Column("browser", Text, nullable=False),
    Column("begun_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True), nullable=False),
    Index("sessions_user_id", "user_id"),
)

# What lets a program in for a user.
tokens = Table(
    "tokens",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.id", name="tokens_user"), nullable=False),
    Column("name", Text, nullable=False),
    # The program holds the value itself.
    Column("value_hash", LargeBinary, nullable=False, unique=True),
    Column("made_at", DateTime(timezone=True), nullable=False),
    Column("ends_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Index("tokens_user_id", "user_id"),
)

# The apps of the users that show codes.
apps = Table(
    "apps",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("user_id", Uuid, ForeignKey("users.id", name="apps_user"), nullable=False),
    Column("name", Text, nullable=False),
    # Sealed with the key of the server.
    Column("secret", LargeBinary, nullable=False),
    # The step of time whose code was used last. None counts twice.
    Column("last_step", BigInteger, nullable=False),
    Column("added_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Index("apps_user_id", "user_id"),
)

# The devices of the users that hold a passkey.
devices = Table(
    "devices",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "user_id", Uuid, ForeignKey("users.id", name="devices_user"), nullable=False
    ),
    Column("name", Text, nullable=False),
    Column("place", Text, nullable=False),
    Column("credential_id", LargeBinary, nullable=False, unique=True),
    # The public key, in the form of WebAuthn.
    Column("credential", LargeBinary, nullable=False),
    Column("counter", BigInteger, nullable=False),
    Column("added_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
    Index("devices_user_id", "user_id"),
)

# Each stands once in place of a second factor. One that was used is removed.
recovery_codes = Table(
    "recovery_codes",
    metadata,
    Column(
        "user_id",
        Uuid,
        ForeignKey("users.id", name="recovery_codes_user"),
        primary_key=True,
    ),
    # Made with the key of the server.
    Column("code_hash", LargeBinary, primary_key=True),
)

# What happened to the users. An entry outlasts the user it is about, so none of the two
# ids has to exist.
sign_ins = Table(
    "sign_ins",
    metadata,
    Column("number", BigInteger, Identity(always=True), primary_key=True),
    Column("time", DateTime(timezone=True), nullable=False),
    Column("kind", Text, nullable=False),
    Column("address", Text, nullable=False),
    # Missing for a name that nobody has.
    Column("user_id", Uuid),
    # Who did it, when that was somebody else.
    Column("by_id", Uuid),
    # The name of a token or of a device.
    Column("about", Text),
    Index("sign_ins_time", "time"),
    Index("sign_ins_user_id", "user_id", "number"),
)
