"""Keep the marks of compacted histories and what a person asks of them."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "steps", sa.Column("sort", sa.Text, nullable=False, server_default="message")
    )
    op.add_column("agents", sa.Column("compacts_at", sa.BigInteger))
    op.add_column("agents", sa.Column("wish_id", sa.Uuid))
    op.add_column("agents", sa.Column("wish_keep", sa.Text))
    op.add_column("agents", sa.Column("wish_time", sa.DateTime(timezone=True)))
    op.add_column(
        "agents",
        sa.Column("wish_begun", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column("runs", sa.Column("keep", sa.Text))


def downgrade() -> None:
    op.drop_column("runs", "keep")
    for column in ("wish_begun", "wish_time", "wish_keep", "wish_id", "compacts_at"):
        op.drop_column("agents", column)
    op.drop_column("steps", "sort")
