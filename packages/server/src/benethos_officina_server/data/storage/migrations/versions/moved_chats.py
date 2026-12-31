"""Keep when a chat became a thread of a project, and after which run."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0061"
down_revision = "0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("threads", sa.Column("from_chat_at", sa.DateTime(timezone=True)))
    op.add_column("threads", sa.Column("from_chat_run", sa.BigInteger))


def downgrade() -> None:
    op.drop_column("threads", "from_chat_run")
    op.drop_column("threads", "from_chat_at")
