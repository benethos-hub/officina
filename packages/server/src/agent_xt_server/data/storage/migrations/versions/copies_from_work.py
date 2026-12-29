"""Let the copy of an agent begin with the work of another one."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

_COLUMNS = ("copy_start", "commit")


def upgrade() -> None:
    for column in _COLUMNS:
        op.add_column("agents", sa.Column(column, sa.Text))


def downgrade() -> None:
    for column in reversed(_COLUMNS):
        op.drop_column("agents", column)
