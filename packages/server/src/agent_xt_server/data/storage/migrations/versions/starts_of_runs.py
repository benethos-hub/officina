"""Store where a run started and which branch it left."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

_COLUMNS = ("start_branch", "start_commit", "branch", "commit")


def upgrade() -> None:
    for column in _COLUMNS:
        op.add_column("runs", sa.Column(column, sa.Text))


def downgrade() -> None:
    op.execute("DELETE FROM tasks WHERE kind = 'remove_reading_copy'")
    for column in _COLUMNS:
        op.drop_column("runs", column)
