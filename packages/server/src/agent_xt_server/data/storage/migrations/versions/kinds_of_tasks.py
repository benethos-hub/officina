"""Tell a task to close a working copy from a task for a turn."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tasks", sa.Column("kind", sa.Text, nullable=False, server_default="turn")
    )
    # From now on every task names its kind.
    op.alter_column("tasks", "kind", server_default=None)


def downgrade() -> None:
    op.execute("DELETE FROM tasks WHERE kind <> 'turn'")
    op.drop_column("tasks", "kind")
