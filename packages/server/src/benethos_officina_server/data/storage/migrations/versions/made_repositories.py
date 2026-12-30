"""Let a project ask for a repository that the system makes."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column(
            "makes_repository", sa.Boolean, nullable=False, server_default=sa.false()
        ),
    )
    op.alter_column("projects", "makes_repository", server_default=None)


def downgrade() -> None:
    op.drop_column("projects", "makes_repository")
