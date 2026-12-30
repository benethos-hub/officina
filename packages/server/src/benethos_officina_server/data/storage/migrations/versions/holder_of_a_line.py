"""Store which run holds the line of a thread."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("threads", sa.Column("held_by", sa.Uuid))
    # The last run that failed or was stopped. When it was one that a person took
    # out, a wrong run is named. The line is held all the same.
    op.execute(
        "UPDATE threads SET held_by = (SELECT runs.id FROM runs"
        " WHERE runs.thread_id = threads.id AND runs.state IN ('failed', 'stopped')"
        " ORDER BY runs.place DESC LIMIT 1) WHERE held"
    )
    op.drop_column("threads", "held")


def downgrade() -> None:
    op.add_column("threads", sa.Column("held", sa.Boolean))
    op.execute("UPDATE threads SET held = held_by IS NOT NULL")
    op.alter_column("threads", "held", nullable=False)
    op.drop_column("threads", "held_by")
