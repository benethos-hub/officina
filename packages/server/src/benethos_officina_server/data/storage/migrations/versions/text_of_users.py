"""Give a user a text for their own agents."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("text", sa.Text, nullable=False, server_default="")
    )


def downgrade() -> None:
    op.drop_column("users", "text")
