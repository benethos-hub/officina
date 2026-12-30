"""Store which runs a console folded and the summary of its conversation."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("folds_to", sa.BigInteger))
    op.add_column("runs", sa.Column("conversation", sa.Text))


def downgrade() -> None:
    op.drop_column("runs", "conversation")
    op.drop_column("runs", "folds_to")
