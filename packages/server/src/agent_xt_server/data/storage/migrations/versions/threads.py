"""Create the table of the threads and give a run its place in one."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "threads",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid,
            sa.ForeignKey("projects.id", name="threads_project"),
            nullable=False,
        ),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("short", sa.Text, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("held", sa.Boolean, nullable=False),
        sa.Column("branch", sa.Text),
        sa.Column(
            "opened_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("project_id", "short", name="threads_short_of_project"),
    )
    op.add_column("runs", sa.Column("thread_id", sa.Uuid))
    op.add_column("runs", sa.Column("place", sa.BigInteger))
    op.create_foreign_key("runs_thread", "runs", "threads", ["thread_id"], ["id"])
    op.create_unique_constraint("runs_place_in_thread", "runs", ["thread_id", "place"])


def downgrade() -> None:
    op.drop_column("runs", "place")
    op.drop_column("runs", "thread_id")
    op.drop_table("threads")
