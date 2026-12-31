"""Keep since when an agent is paused, when it goes on and who let it."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0067"
down_revision = "0066"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("paused_since", sa.DateTime(timezone=True)))
    op.add_column("agents", sa.Column("goes_on_at", sa.DateTime(timezone=True)))
    op.add_column("agents", sa.Column("went_on_by_id", sa.Uuid))


def downgrade() -> None:
    """Let the paused agents go on at once. Nothing would wake them any more."""
    op.execute(
        "INSERT INTO tasks (id, agent_id, kind, ended)"
        " SELECT gen_random_uuid(), id, 'turn', false FROM agents"
        " WHERE state = 'paused'"
    )
    op.execute(
        "UPDATE agents SET state = 'ready', went_on = 'worker_stopped'"
        " WHERE state = 'paused'"
    )
    for column in ("went_on_by_id", "goes_on_at", "paused_since"):
        op.drop_column("agents", column)
