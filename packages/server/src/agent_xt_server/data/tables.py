"""The tables of the database as the newest revision leaves them."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

runs = Table(
    "runs",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("task", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column(
        "opened_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
)

events = Table(
    "events",
    metadata,
    # Grows with every event. The browser asks for what comes after one.
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    Column("id", Uuid, nullable=False),
    Column("run_id", Uuid, ForeignKey("runs.id", name="events_run"), nullable=False),
    Column("agent_id", Uuid, nullable=False),
    Column("turn", BigInteger, nullable=False),
    Column("seq", BigInteger, nullable=False),
    Column("time", DateTime(timezone=True), nullable=False),
    Column("kind", Text, nullable=False),
    Column("data", JSONB, nullable=False),
    Column(
        "received_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    UniqueConstraint("id", name="events_id"),
    UniqueConstraint("run_id", "agent_id", "seq", name="events_seq_of_agent"),
    Index("events_of_run", "run_id", "position"),
)
