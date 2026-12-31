"""Keep what a point is for in one line, and how long the directory of them gets."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0055"
down_revision = "0054"
branch_labels = None
depends_on = None

# Each new column with what the rows from before get.
_NEW = (
    ("points", "line", sa.Text, ""),
    ("projects", "directory_size", sa.BigInteger, "2000"),
)


def upgrade() -> None:
    for table, name, kind, value in _NEW:
        column = sa.Column(name, kind, nullable=False, server_default=value)
        op.add_column(table, column)
        op.alter_column(table, name, server_default=None)


def downgrade() -> None:
    for table, name, _, _ in _NEW:
        op.drop_column(table, name)
