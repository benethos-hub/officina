"""Keep the repository of a project packed for a person, for a short time."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0062"
down_revision = "0060"
branch_labels = None
depends_on = None


def _time(name: str) -> sa.Column[object]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


def upgrade() -> None:
    op.create_table(
        "repository_packs",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid,
            sa.ForeignKey("projects.id", name="repository_packs_project"),
            nullable=False,
            unique=True,
        ),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("attempt", sa.BigInteger, nullable=False),
        _time("asked_at"),
        _time("changed_at"),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("commit", sa.Text),
        sa.Column("committed_at", sa.DateTime(timezone=True)),
        sa.Column("branch", sa.Text),
        sa.Column("size", sa.BigInteger),
        sa.Column("left_out", JSONB, nullable=False),
        sa.Column("more_left_out", sa.BigInteger, nullable=False),
        sa.Column("reason", sa.Text),
    )
    op.create_table(
        "repository_pack_parts",
        sa.Column(
            "pack_id",
            sa.Uuid,
            sa.ForeignKey(
                "repository_packs.id",
                name="repository_pack_parts_pack",
                ondelete="CASCADE",
            ),
            primary_key=True,
        ),
        sa.Column("number", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("content", sa.LargeBinary, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("repository_pack_parts")
    op.drop_table("repository_packs")
