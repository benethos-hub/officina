"""Keep why an agent goes on."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("went_on", sa.Text))
    # So far the reason followed from the number of the lost turns. An agent in
    # its first turn has none.
    op.execute(
        "UPDATE agents SET went_on ="
        " CASE WHEN lost_turns > 0 THEN 'worker_lost' ELSE 'results' END"
        " WHERE turn > 1 OR (turn = 1 AND NOT turn_open)"
    )


def downgrade() -> None:
    op.drop_column("agents", "went_on")
