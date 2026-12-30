"""Create the table of the sealed credentials for remotes."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "credentials",
        sa.Column(
            "project_id",
            sa.Uuid,
            sa.ForeignKey("projects.id", name="credentials_project"),
            primary_key=True,
        ),
        sa.Column("sealed", sa.LargeBinary, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("credentials")
