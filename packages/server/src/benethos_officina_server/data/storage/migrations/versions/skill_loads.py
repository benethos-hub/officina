"""Find the newest load of a skill among the events."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "events_of_skills",
        "events",
        [sa.text("(data ->> 'skill')"), "position"],
        postgresql_where=sa.text("kind = 'skill_load_ended'"),
    )


def downgrade() -> None:
    op.drop_index("events_of_skills", "events")
