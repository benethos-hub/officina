"""The tables of the packed repositories. They belong to those in ``tables``."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    LargeBinary,
    Table,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from benethos_officina_server.data.storage.tables import metadata

repository_packs = Table(
    "repository_packs",
    metadata,
    # A pack that is handed to the workers once more gets another one.
    Column("id", Uuid, primary_key=True),
    # A new pack takes the place of the one before.
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="repository_packs_project"),
        nullable=False,
        unique=True,
    ),
    Column("state", Text, nullable=False),
    Column("attempt", BigInteger, nullable=False),
    Column(
        "asked_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column(
        "changed_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("published_at", DateTime(timezone=True)),
    # What was packed. These are missing until the first part is there.
    Column("commit", Text),
    Column("committed_at", DateTime(timezone=True)),
    Column("branch", Text),
    Column("size", BigInteger),
    Column("left_out", JSONB, nullable=False),
    Column("more_left_out", BigInteger, nullable=False),
    Column("reason", Text),
)

repository_pack_parts = Table(
    "repository_pack_parts",
    metadata,
    Column(
        "pack_id",
        Uuid,
        ForeignKey(
            "repository_packs.id",
            name="repository_pack_parts_pack",
            ondelete="CASCADE",
        ),
        primary_key=True,
    ),
    Column("number", BigInteger, primary_key=True, autoincrement=False),
    Column("content", LargeBinary, nullable=False),
)
