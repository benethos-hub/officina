"""Keep which user did what in the projects."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0063"
down_revision = "0054"
branch_labels = None
depends_on = None

# An act outlasts the user who did it, so none of the ids has to exist.
_USERS = (
    ("threads", "opened_by_id"),
    ("threads", "closed_by_id"),
    ("threads", "result_asked_by_id"),
    ("runs", "entered_by_id"),
    ("runs", "stopped_by_id"),
    ("person_messages", "by_id"),
    ("calls", "answered_by_id"),
    ("agents", "wish_by_id"),
    ("files", "by_id"),
    ("files", "removed_by_id"),
    ("credentials", "by_id"),
    ("point_changes", "by_id"),
    ("settings_for_all", "by_id"),
)


def upgrade() -> None:
    for table, name in _USERS:
        op.add_column(table, sa.Column(name, sa.Uuid))
    op.add_column("files", sa.Column("removed_by", sa.Text))
    op.add_column(
        "settings_for_all", sa.Column("changed_at", sa.DateTime(timezone=True))
    )
    op.create_table(
        "project_changes",
        sa.Column("number", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid,
            sa.ForeignKey("projects.id", name="project_changes_project"),
            nullable=False,
        ),
        sa.Column(
            "time",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.Column("by_id", sa.Uuid),
        sa.Column("what", sa.Text, nullable=False),
        sa.Column("about", JSONB, nullable=False),
    )
    op.create_index(
        "project_changes_of_project", "project_changes", ["project_id", "number"]
    )


def downgrade() -> None:
    op.drop_table("project_changes")
    op.drop_column("settings_for_all", "changed_at")
    op.drop_column("files", "removed_by")
    for table, name in reversed(_USERS):
        op.drop_column(table, name)
