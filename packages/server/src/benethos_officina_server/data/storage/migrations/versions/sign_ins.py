"""Create the record of what happened to the users, and note when a password was set."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0056"
down_revision = "0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_set_at", sa.DateTime(timezone=True)))
    op.create_table(
        "sign_ins",
        sa.Column("number", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("address", sa.Text, nullable=False),
        sa.Column("user_id", sa.Uuid),
        sa.Column("by_id", sa.Uuid),
        sa.Column("about", sa.Text),
    )
    op.create_index("sign_ins_time", "sign_ins", ["time"])
    op.create_index("sign_ins_user_id", "sign_ins", ["user_id", "number"])


def downgrade() -> None:
    op.drop_table("sign_ins")
    op.drop_column("users", "password_set_at")
