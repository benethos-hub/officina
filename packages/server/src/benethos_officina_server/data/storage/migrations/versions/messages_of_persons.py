"""Create the table of what persons wrote to the agents."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "person_messages",
        sa.Column(
            "position", sa.BigInteger, sa.Identity(always=True), primary_key=True
        ),
        sa.Column("id", sa.Uuid, nullable=False),
        sa.Column(
            "agent_id",
            sa.Uuid,
            sa.ForeignKey("agents.id", name="person_messages_agent"),
            nullable=False,
        ),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.Text),
        sa.UniqueConstraint("id", name="person_messages_id"),
    )
    op.create_index(
        "person_messages_waiting",
        "person_messages",
        ["agent_id", "position"],
        postgresql_where=sa.text("outcome IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("person_messages")
