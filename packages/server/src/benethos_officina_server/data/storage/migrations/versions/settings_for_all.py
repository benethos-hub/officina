"""Keep what a person sets for all projects."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0058"
down_revision = "0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "settings_for_all",
        sa.Column("is_only", sa.Boolean, primary_key=True),
        sa.Column("writing_rules", sa.Text, nullable=False),
        sa.Column("answer_language", sa.Text, nullable=False),
        sa.Column("new_project", JSONB, nullable=False),
        sa.CheckConstraint("is_only", name="settings_for_all_only"),
    )


def downgrade() -> None:
    op.drop_table("settings_for_all")
