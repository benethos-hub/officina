"""Keep which file of the repository a saved file is a copy of."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("files", sa.Column("copy_of", sa.Text))


def downgrade() -> None:
    op.drop_column("files", "copy_of")
