"""Create the tables of the runs and the events."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("task", sa.Text, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column(
            "opened_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_table(
        "events",
        sa.Column(
            "position", sa.BigInteger, sa.Identity(always=True), primary_key=True
        ),
        sa.Column("id", sa.Uuid, nullable=False),
        sa.Column(
            "run_id",
            sa.Uuid,
            sa.ForeignKey("runs.id", name="events_run"),
            nullable=False,
        ),
        sa.Column("agent_id", sa.Uuid, nullable=False),
        sa.Column("seq", sa.BigInteger, nullable=False),
        sa.Column("time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("data", JSONB, nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("id", name="events_id"),
        sa.UniqueConstraint("run_id", "agent_id", "seq", name="events_seq_of_agent"),
    )
    op.create_index("events_of_run", "events", ["run_id", "position"])


def downgrade() -> None:
    op.drop_table("events")
    op.drop_table("runs")
