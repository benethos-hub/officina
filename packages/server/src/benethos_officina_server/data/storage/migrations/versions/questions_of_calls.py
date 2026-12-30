"""Keep what an agent asked with the call that waited for the answer."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("calls", sa.Column("question", sa.Text))


def downgrade() -> None:
    op.drop_column("calls", "question")
