"""Archive a project and free its name."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("archived_at", sa.DateTime(timezone=True)))
    op.drop_constraint("projects_name", "projects")
    op.create_index(
        "projects_name",
        "projects",
        ["name"],
        unique=True,
        postgresql_where=sa.text("archived_at IS NULL"),
    )


def downgrade() -> None:
    # It fails when two projects have the same name by now.
    op.drop_index("projects_name", "projects")
    op.create_unique_constraint("projects_name", "projects", ["name"])
    op.drop_column("projects", "archived_at")
