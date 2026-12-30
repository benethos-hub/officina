"""Let a project keep its files on a disk."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("files_at", sa.Text, nullable=False, server_default="server"),
    )
    op.alter_column("projects", "files_at", server_default=None)


def downgrade() -> None:
    op.drop_column("projects", "files_at")
