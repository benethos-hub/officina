"""Keep whether a file of a project is an attachment or a result."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

# The first version of a name decided. Without a run a person saved it.
_FILL = """
UPDATE files SET belongs_to = CASE
    WHEN coalesce(
        (
            SELECT first.run_id IS NULL
            FROM files AS first
            WHERE first.project_id = files.project_id
                AND first.name = files.name
                AND first.version IS NOT NULL
            ORDER BY first.version
            LIMIT 1
        ),
        files.run_id IS NULL
    )
    THEN 'attachments'
    ELSE 'results'
END
"""


def upgrade() -> None:
    op.add_column("files", sa.Column("belongs_to", sa.Text))
    op.execute(_FILL)
    op.alter_column("files", "belongs_to", nullable=False)


def downgrade() -> None:
    op.drop_column("files", "belongs_to")
