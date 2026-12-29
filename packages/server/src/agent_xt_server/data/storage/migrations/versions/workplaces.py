"""Give an agent a workplace, which can be without a working copy."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

# The stored type of an agent keeps the names that the files of the types use.
_RENAME = """
UPDATE agents
SET type = (type - '{old}') || jsonb_build_object('{new}', type -> '{old}')
WHERE type ? '{old}'
"""


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column("has_copy", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE agents SET has_copy = copy_owner IS NOT NULL")
    op.alter_column("agents", "has_copy", server_default=None)
    op.execute(_RENAME.format(old="working_copy", new="workplace"))


def downgrade() -> None:
    op.execute(_RENAME.format(old="workplace", new="working_copy"))
    op.drop_column("agents", "has_copy")
