"""Take the field for a larger model out of the stored agent types."""

from __future__ import annotations

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE agents SET type = type - 'adviser'")


def downgrade() -> None:
    op.execute("""UPDATE agents SET type = type || '{"adviser": null}'""")
