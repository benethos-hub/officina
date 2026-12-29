"""Keep the question of an agent, and calls that wait for no child."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("question", sa.Text))
    op.alter_column("calls", "child_id", nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM calls WHERE child_id IS NULL")
    op.alter_column("calls", "child_id", nullable=False)
    op.drop_column("agents", "question")
