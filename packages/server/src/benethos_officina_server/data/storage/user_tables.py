"""The tables of the users. They belong to those in ``tables``."""

from __future__ import annotations

from sqlalchemy import Boolean, Column, DateTime, Table, Text, Uuid, func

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
)
