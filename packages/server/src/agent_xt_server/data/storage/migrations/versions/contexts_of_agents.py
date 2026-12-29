"""Keep how much of the context of its model an agent uses."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

_COLUMNS = ("context_tokens", "context_window")


def upgrade() -> None:
    for column in _COLUMNS:
        op.add_column("agents", sa.Column(column, sa.BigInteger))


def downgrade() -> None:
    for column in reversed(_COLUMNS):
        op.drop_column("agents", column)
