"""The tables of the memory."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Table,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB

from benethos_officina_common.messaging.memory import FindingOutcome, PointKind
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.tables.columns import one_of, set_by_clock
from benethos_officina_server.data.storage.tables.metadata import metadata


def _to_point(name: str, *, key: str) -> Column[int]:
    """Refer to another point, which can be removed."""
    other = ForeignKey("points.id", ondelete="SET NULL")
    return Column(name, BigInteger, other, key=key)


def _size_of(*texts: str) -> Column[int]:
    """Hold how many bytes some texts of a row have. The database counts them."""
    parts = (f"coalesce(octet_length({one}), 0)" for one in texts)
    return Column(
        "size", BigInteger, Computed(" + ".join(parts), persisted=True), nullable=False
    )


points = Table(
    "points",
    metadata,
    # An agent names a point with it.
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    one_of("level", PointLevel, nullable=False),
    Column("project_id", Uuid, ForeignKey("projects.id"), nullable=False),
    # A point of an agent names both, one of a thread the thread and one of a project
    # neither.
    Column("thread_id", Uuid, ForeignKey("threads.id")),
    Column("agent_id", Uuid, ForeignKey("agents.id")),
    Column("turn", BigInteger),
    one_of("kind", PointKind, nullable=False),
    Column("text", Text, nullable=False),
    # What a later agent needs it for. Empty when nobody said it.
    Column("line", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("evidence", JSONB, nullable=False),
    one_of("state", PointState, nullable=False),
    one_of("outcome", FindingOutcome),
    Column("outcome_reason", Text, nullable=False),
    Column("found_by_agent_id", Uuid, ForeignKey("agents.id"), key="found_by"),
    _to_point("made_from_point_id", key="made_from"),
    _to_point("corrects_point_id", key="corrects"),
    Column("pinned", Boolean, nullable=False),
    _to_point("replaced_by_point_id", key="replaced_by"),
    Column("original_removed", Boolean, nullable=False),
    # Whether a person decides on it, and what the coordinator says about that.
    Column("for_person", Boolean, nullable=False),
    Column("question", Text),
    _to_point("against_point_id", key="against"),
    Column("against_instructions", Boolean, nullable=False),
    # The run of the console that was told of it last.
    Column("told_in_run_id", Uuid, ForeignKey("runs.id"), key="told_in"),
    set_by_clock("created_at"),
    _size_of("text", "line", "reason", "evidence::text", "outcome_reason", "question"),
    CheckConstraint(
        "CASE level"
        " WHEN 'agent' THEN agent_id IS NOT NULL AND thread_id IS NOT NULL"
        " WHEN 'thread' THEN agent_id IS NULL AND thread_id IS NOT NULL"
        " ELSE agent_id IS NULL AND thread_id IS NULL END",
        name="place",
    ),
    CheckConstraint("(kind = 'finding') = (outcome IS NOT NULL)", name="finding"),
    # The coordinator keeps its notes in the console, which is a thread.
    CheckConstraint("kind <> 'note' OR level = 'thread'", name="note"),
    CheckConstraint(
        "NOT pinned OR (level = 'project' AND state = 'in_use')", name="pin"
    ),
    Index(None, "project_id", "level", "state"),
    Index(None, "thread_id"),
    Index(None, "agent_id"),
    Index(None, "made_from"),
    # Without these three the removal of a point reads the whole table.
    Index(None, "corrects"),
    Index(None, "replaced_by"),
    Index(None, "against"),
    # What a run of the console was told of.
    Index(
        "points_told_in_idx",
        "told_in",
        postgresql_where=Column("told_in_run_id").is_not(None),
    ),
)


point_changes = Table(
    "point_changes",
    metadata,
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    Column(
        "point_id",
        BigInteger,
        ForeignKey("points.id", ondelete="CASCADE"),
        nullable=False,
    ),
    # The same for everything that was done together.
    Column("decision_id", Uuid, nullable=False, key="decision"),
    one_of("what", PointChange, nullable=False),
    one_of("by", PointAuthor, nullable=False),
    # The user, when a person did it.
    Column("by_user_id", Uuid, key="by_id"),
    Column("agent_id", Uuid, ForeignKey("agents.id")),
    Column("run_id", Uuid, ForeignKey("runs.id")),
    Column("reason", Text, nullable=False),
    # The fields that it changed, as they were before.
    Column("before", JSONB, nullable=False),
    set_by_clock("happened_at", key="time"),
    _size_of("reason", "before::text"),
    CheckConstraint("(by = 'person') = (by_user_id IS NOT NULL)", name="user"),
    # With the size in it the archives are added up from the index alone.
    Index(None, "point_id", "position", postgresql_include=["size"]),
    Index(None, "decision"),
)


# The directory of the memory of a project by subject, as an agent wrote it last.
memory_directories = Table(
    "memory_directories",
    metadata,
    Column("project_id", Uuid, ForeignKey("projects.id"), primary_key=True),
    # Up to which change of a point the last run was told of the entries that was to
    # write one.
    Column("asked_to", BigInteger, nullable=False),
    # These are missing until one was written: the text and what it was made from, up to
    # which change it reaches, and the run that wrote it.
    Column("text", Text),
    Column("subjects", JSONB(none_as_null=True)),
    Column("reaches_to", BigInteger),
    Column("run_id", Uuid, ForeignKey("runs.id")),
    Column("written_at", DateTime(timezone=True)),
    CheckConstraint(
        "num_nulls(text, subjects, reaches_to, run_id, written_at) IN (0, 5)",
        name="written",
    ),
)
