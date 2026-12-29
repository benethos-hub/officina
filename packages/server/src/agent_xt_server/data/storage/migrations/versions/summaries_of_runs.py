"""Store the summary that a run of a console leaves of itself."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("summary", sa.Text))


def downgrade() -> None:
    op.drop_column("runs", "summary")
