"""Let a project say which skills its agents may use. It begins with all."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    column = sa.Column("skills", JSONB, nullable=False, server_default='"all"')
    op.add_column("projects", column)
    op.alter_column("projects", "skills", server_default=None)


def downgrade() -> None:
    op.drop_column("projects", "skills")
