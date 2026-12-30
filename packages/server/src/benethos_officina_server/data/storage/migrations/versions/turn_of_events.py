"""Give every event the number of its turn.

The events of the first contract have none. They and their runs are removed.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM events")
    op.execute("DELETE FROM runs")
    op.add_column("events", sa.Column("turn", sa.BigInteger, nullable=False))


def downgrade() -> None:
    op.drop_column("events", "turn")
