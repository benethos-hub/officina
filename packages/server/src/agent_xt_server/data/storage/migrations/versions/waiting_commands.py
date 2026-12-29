"""Store the commands that wait for the verdict of a person."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("calls", sa.Column("command", sa.Text))
    op.add_column("calls", sa.Column("reason", sa.Text))


def downgrade() -> None:
    op.drop_column("calls", "reason")
    op.drop_column("calls", "command")
