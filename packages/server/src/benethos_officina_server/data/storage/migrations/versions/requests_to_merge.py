"""Keep which product runs at a remote, and the request to merge of a result."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0065"
down_revision = "0064"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("git_server", sa.Text))
    op.add_column(
        "threads",
        sa.Column("result_request_to_merge", JSONB(none_as_null=True)),
    )


def downgrade() -> None:
    op.drop_column("threads", "result_request_to_merge")
    op.drop_column("projects", "git_server")
