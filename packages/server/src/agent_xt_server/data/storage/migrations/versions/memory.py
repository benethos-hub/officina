"""Keep the points of agents, threads and projects, and what was done with them."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

# The settings of a project for its memory, each with what a project gets that is there
# already.
_SETTINGS = (
    ("memory", sa.Text, "auto"),
    ("pinned_size", sa.BigInteger, "4000"),
    ("thread_points_size", sa.BigInteger, "2000"),
    ("archive_size", sa.BigInteger, "10000000"),
)


def _to_point(name: str) -> sa.Column[int]:
    key = sa.ForeignKey("points.id", name=f"points_{name}", ondelete="SET NULL")
    return sa.Column(name, sa.BigInteger, key)


def _time(name: str) -> sa.Column[object]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.clock_timestamp(),
    )


def upgrade() -> None:
    for name, kind, value in _SETTINGS:
        column = sa.Column(name, kind, nullable=False, server_default=value)
        op.add_column("projects", column)
        op.alter_column("projects", name, server_default=None)
    op.create_table(
        "points",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("level", sa.Text, nullable=False),
        sa.Column(
            "project_id", sa.Uuid, sa.ForeignKey("projects.id", name="points_project")
        ),
        sa.Column(
            "thread_id", sa.Uuid, sa.ForeignKey("threads.id", name="points_thread")
        ),
        sa.Column("agent_id", sa.Uuid, sa.ForeignKey("agents.id", name="points_agent")),
        sa.Column("turn", sa.BigInteger),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("evidence", JSONB, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("outcome", sa.Text),
        sa.Column("outcome_reason", sa.Text, nullable=False),
        sa.Column(
            "found_by", sa.Uuid, sa.ForeignKey("agents.id", name="points_found_by")
        ),
        _to_point("made_from"),
        _to_point("corrects"),
        sa.Column("pinned", sa.Boolean, nullable=False),
        _to_point("replaced_by"),
        sa.Column("original_removed", sa.Boolean, nullable=False),
        sa.Column("for_person", sa.Boolean, nullable=False),
        sa.Column("question", sa.Text),
        _to_point("against"),
        sa.Column("against_instructions", sa.Boolean, nullable=False),
        _time("created_at"),
    )
    op.create_index("points_of_project", "points", ["project_id", "level", "state"])
    op.create_index("points_of_thread", "points", ["thread_id"])
    op.create_index("points_of_agent", "points", ["agent_id"])
    op.create_index("points_by_origin", "points", ["made_from"])
    op.create_table(
        "point_changes",
        sa.Column(
            "position", sa.BigInteger, sa.Identity(always=True), primary_key=True
        ),
        sa.Column(
            "point_id",
            sa.BigInteger,
            sa.ForeignKey("points.id", name="point_changes_point", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("decision", sa.Uuid, nullable=False),
        sa.Column("what", sa.Text, nullable=False),
        sa.Column("by", sa.Text, nullable=False),
        sa.Column(
            "agent_id", sa.Uuid, sa.ForeignKey("agents.id", name="point_changes_agent")
        ),
        sa.Column(
            "run_id", sa.Uuid, sa.ForeignKey("runs.id", name="point_changes_run")
        ),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("before", JSONB, nullable=False),
        _time("time"),
    )
    op.create_index("changes_of_point", "point_changes", ["point_id", "position"])
    op.create_index("changes_of_decision", "point_changes", ["decision"])


def downgrade() -> None:
    op.drop_table("point_changes")
    op.drop_table("points")
    for name, _, _ in _SETTINGS:
        op.drop_column("projects", name)
