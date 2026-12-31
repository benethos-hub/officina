"""Keep the memory of a project on ``manual`` or ``auto`` alone.

The mode ``ai`` did nothing that ``auto`` does not do, and it is gone from the API.
"""

from __future__ import annotations

from alembic import op

revision = "0066"
down_revision = "0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE projects SET memory = 'auto' WHERE memory = 'ai'")
    op.execute(
        "UPDATE settings_for_all"
        " SET new_project = jsonb_set(new_project, '{memory}', '\"auto\"')"
        " WHERE new_project ->> 'memory' = 'ai'"
    )


def downgrade() -> None:
    """Leave the values. Which of them was ``ai`` is not kept."""
