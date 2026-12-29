"""Let a project name folders that its agents read."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects", sa.Column("folders", JSONB, nullable=False, server_default="[]")
    )
    op.alter_column("projects", "folders", server_default=None)


def downgrade() -> None:
    op.drop_column("projects", "folders")
