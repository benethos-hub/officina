"""Give a project a remote, and a run the state of it that it started at."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

_OF_RUNS = ("remote_branch", "remote_commit")


def upgrade() -> None:
    op.add_column("projects", sa.Column("remote", sa.Text))
    for column in _OF_RUNS:
        op.add_column("runs", sa.Column(column, sa.Text))


def downgrade() -> None:
    op.execute("DELETE FROM events WHERE kind = 'branch_pushed'")
    for column in reversed(_OF_RUNS):
        op.drop_column("runs", column)
    op.drop_column("projects", "remote")
