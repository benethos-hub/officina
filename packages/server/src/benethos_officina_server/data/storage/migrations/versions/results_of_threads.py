"""Keep what became of the result of a thread, and whether it moves the start."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

_OF_THREADS: dict[str, Any] = {
    "result_state": sa.Text,
    "result_commit": sa.Text,
    "result_branch": sa.Text,
    "result_asked_at": sa.DateTime(timezone=True),
}


def upgrade() -> None:
    for name, kind in _OF_THREADS.items():
        op.add_column("threads", sa.Column(name, kind))
    op.add_column(
        "projects",
        sa.Column("moves_start", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.alter_column("projects", "moves_start", server_default=None)


def downgrade() -> None:
    op.execute("DELETE FROM tasks WHERE kind = 'bring_in'")
    op.drop_column("projects", "moves_start")
    for name in _OF_THREADS:
        op.drop_column("threads", name)
