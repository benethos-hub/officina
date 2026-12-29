"""Create the tables of the agents, their steps and their tasks.

An event belongs to a stored agent now. The runs before had none, so they
and their events are removed.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM events")
    op.execute("DELETE FROM runs")
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "run_id",
            sa.Uuid,
            sa.ForeignKey("runs.id", name="agents_run"),
            nullable=False,
        ),
        sa.Column(
            "parent_id", sa.Uuid, sa.ForeignKey("agents.id", name="agents_parent")
        ),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("task", sa.Text, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("turn", sa.BigInteger, nullable=False),
        sa.Column("turn_open", sa.Boolean, nullable=False),
        sa.Column("turn_request", sa.Uuid),
        sa.Column("lost_turns", sa.BigInteger, nullable=False),
        sa.Column("input_tokens", sa.BigInteger, nullable=False),
        sa.Column("output_tokens", sa.BigInteger, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
    )
    op.create_index("agents_of_run", "agents", ["run_id", "created_at"])
    op.create_table(
        "steps",
        sa.Column(
            "agent_id",
            sa.Uuid,
            sa.ForeignKey("agents.id", name="steps_agent"),
            primary_key=True,
        ),
        sa.Column("number", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("turn", sa.BigInteger, nullable=False),
        sa.Column("message", sa.LargeBinary, nullable=False),
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "agent_id",
            sa.Uuid,
            sa.ForeignKey("agents.id", name="tasks_agent"),
            nullable=False,
        ),
        sa.Column("ended", sa.Boolean, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.Column("published_at", sa.DateTime(timezone=True)),
    )
    op.create_index("tasks_of_agent", "tasks", ["agent_id"])
    op.create_index(
        "tasks_to_publish",
        "tasks",
        ["created_at"],
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.create_foreign_key("events_agent", "events", "agents", ["agent_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("events_agent", "events", type_="foreignkey")
    op.drop_table("tasks")
    op.drop_table("steps")
    op.drop_table("agents")
