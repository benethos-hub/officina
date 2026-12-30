"""Let a project name pages that its agents read."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects", sa.Column("links", JSONB, nullable=False, server_default="[]")
    )
    op.alter_column("projects", "links", server_default=None)


def downgrade() -> None:
    op.drop_column("projects", "links")
