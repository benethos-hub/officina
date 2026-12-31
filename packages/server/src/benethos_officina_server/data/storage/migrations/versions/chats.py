"""Let a thread stand without a project. That is a chat."""

from __future__ import annotations

from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("threads", "project_id", nullable=True)
    op.create_check_constraint(
        "threads_project_or_chat",
        "threads",
        "(project_id IS NULL) = (kind = 'chat')",
    )


def downgrade() -> None:
    op.drop_constraint("threads_project_or_chat", "threads")
    op.alter_column("threads", "project_id", nullable=False)
