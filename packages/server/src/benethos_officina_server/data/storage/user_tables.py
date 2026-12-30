"""The tables of the users. They belong to those in ``tables``."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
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
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("last_sign_in_at", DateTime(timezone=True)),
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
