"""Create the tables of the apps that show codes and of the recovery codes."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0059"
down_revision = "0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "apps",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid,
            sa.ForeignKey("users.id", name="apps_user"),
            nullable=False,
        ),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("secret", sa.LargeBinary, nullable=False),
        sa.Column("last_step", sa.BigInteger, nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
    )
    op.create_index("apps_user_id", "apps", ["user_id"])
    op.create_table(
        "recovery_codes",
        sa.Column(
            "user_id",
            sa.Uuid,
            sa.ForeignKey("users.id", name="recovery_codes_user"),
            primary_key=True,
        ),
        sa.Column("code_hash", sa.LargeBinary, primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("recovery_codes")
    op.drop_table("apps")
