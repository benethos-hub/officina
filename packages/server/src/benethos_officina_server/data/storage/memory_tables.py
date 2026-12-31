"""The tables of the memory. They belong to those in ``tables``."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Table,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from benethos_officina_server.data.storage.tables import metadata


def _to_point(name: str, constraint: str) -> Column[int]:
    """Refer to another point, which can be removed."""
    key = ForeignKey("points.id", name=constraint, ondelete="SET NULL")
    return Column(name, BigInteger, key)


points = Table(
    "points",
    metadata,
    # An agent names a point with it.
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("level", Text, nullable=False),
    # Missing for the agents of a run without a project.
    Column("project_id", Uuid, ForeignKey("projects.id", name="points_project")),
    Column("thread_id", Uuid, ForeignKey("threads.id", name="points_thread")),
    Column("agent_id", Uuid, ForeignKey("agents.id", name="points_agent")),
    Column("turn", BigInteger),
    Column("kind", Text, nullable=False),
    Column("text", Text, nullable=False),
    # What a later agent needs it for. Empty when nobody said it.
    Column("line", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("evidence", JSONB, nullable=False),
    Column("state", Text, nullable=False),
    Column("outcome", Text),
    Column("outcome_reason", Text, nullable=False),
    Column("found_by", Uuid, ForeignKey("agents.id", name="points_found_by")),
    _to_point("made_from", "points_made_from"),
    _to_point("corrects", "points_corrects"),
    Column("pinned", Boolean, nullable=False),
    _to_point("replaced_by", "points_replaced_by"),
    Column("original_removed", Boolean, nullable=False),
    # Whether a person decides on it, and what the coordinator says about that.
    Column("for_person", Boolean, nullable=False),
    Column("question", Text),
    _to_point("against", "points_against"),
    Column("against_instructions", Boolean, nullable=False),
    # The run of the console that was told of it last.
    Column("told_in", Uuid, ForeignKey("runs.id", name="points_told_in")),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Index("points_of_project", "project_id", "level", "state"),
    Index("points_of_thread", "thread_id"),
    Index("points_of_agent", "agent_id"),
    Index("points_by_origin", "made_from"),
    # Without these three the removal of a point reads the whole table.
    Index("points_by_corrected", "corrects"),
    Index("points_by_successor", "replaced_by"),
    Index("points_by_other", "against"),
)

point_changes = Table(
    "point_changes",
    metadata,
    Column("position", BigInteger, Identity(always=True), primary_key=True),
    Column(
        "point_id",
        BigInteger,
        ForeignKey("points.id", name="point_changes_point", ondelete="CASCADE"),
        nullable=False,
    ),
    # The same for everything that was done together.
    Column("decision", Uuid, nullable=False),
    Column("what", Text, nullable=False),
    Column("by", Text, nullable=False),
    # The user, when a person did it.
    Column("by_id", Uuid),
    Column("agent_id", Uuid, ForeignKey("agents.id", name="point_changes_agent")),
    Column("run_id", Uuid, ForeignKey("runs.id", name="point_changes_run")),
    Column("reason", Text, nullable=False),
    # The fields that it changed, as they were before.
    Column("before", JSONB, nullable=False),
    Column(
        "time",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Index("changes_of_point", "point_id", "position"),
    Index("changes_of_decision", "decision"),
)

# The directory of the memory of a project by subject, as an agent wrote it last.
directories = Table(
    "directories",
    metadata,
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="directories_project"),
        primary_key=True,
    ),
    # Up to which change of a point the last run was told of the entries that was to
    # write one.
    Column("asked_to", BigInteger, nullable=False),
    # These are missing until one was written: the text and what it was made from, up to
    # which change it reaches, and the run that wrote it.
    Column("text", Text),
    Column("subjects", JSONB(none_as_null=True)),
    Column("reaches_to", BigInteger),
    Column("run_id", Uuid, ForeignKey("runs.id", name="directories_run")),
    Column("written_at", DateTime(timezone=True)),
)
