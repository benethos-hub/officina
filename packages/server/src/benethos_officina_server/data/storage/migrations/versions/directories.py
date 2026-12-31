"""Keep a directory of the memory by subject, and the thread in which it is written."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0064"
down_revision = "0062"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "directories",
        sa.Column(
            "project_id",
            sa.Uuid,
            sa.ForeignKey("projects.id", name="directories_project"),
            primary_key=True,
        ),
        sa.Column("asked_to", sa.BigInteger, nullable=False),
        sa.Column("text", sa.Text),
        sa.Column("subjects", JSONB(none_as_null=True)),
        sa.Column("reaches_to", sa.BigInteger),
        sa.Column("run_id", sa.Uuid, sa.ForeignKey("runs.id", name="directories_run")),
        sa.Column("written_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "threads_upkeep_of_project",
        "threads",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'upkeep'"),
    )


def downgrade() -> None:
    op.drop_index("threads_upkeep_of_project", "threads")
    op.drop_table("directories")
