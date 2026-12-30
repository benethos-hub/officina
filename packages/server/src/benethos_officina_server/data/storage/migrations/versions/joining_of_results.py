"""Keep the runs that bring a result in, and why a result stayed out."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("purpose", sa.Text))
    op.add_column("threads", sa.Column("result_reason", sa.Text))
    op.add_column("threads", sa.Column("result_said", sa.Text))
    op.add_column(
        "agents",
        sa.Column("copy_counts", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.alter_column("agents", "copy_counts", server_default=None)


def downgrade() -> None:
    op.execute(
        "UPDATE threads SET result_state = 'beside' WHERE result_state = 'joining'"
    )
    op.execute("DELETE FROM notices WHERE reason = 'stayed_out'")
    op.drop_column("agents", "copy_counts")
    op.drop_column("threads", "result_said")
    op.drop_column("threads", "result_reason")
    op.drop_column("runs", "purpose")
