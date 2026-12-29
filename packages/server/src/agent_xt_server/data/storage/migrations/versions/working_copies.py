"""Store in which working copy an agent works."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for column in ("copy_owner", "copy_origin"):
        op.add_column("agents", sa.Column(column, sa.Uuid))
        op.create_foreign_key(f"agents_{column}", "agents", "agents", [column], ["id"])


def downgrade() -> None:
    op.drop_column("agents", "copy_origin")
    op.drop_column("agents", "copy_owner")
