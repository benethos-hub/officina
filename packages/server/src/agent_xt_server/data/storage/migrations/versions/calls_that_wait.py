"""Create the table of the calls that wait for something outside their turn."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calls",
        sa.Column(
            "agent_id",
            sa.Uuid,
            sa.ForeignKey("agents.id", name="calls_agent"),
            primary_key=True,
        ),
        sa.Column("step", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("call_id", sa.Text, primary_key=True),
        sa.Column(
            "child_id",
            sa.Uuid,
            sa.ForeignKey("agents.id", name="calls_child"),
            nullable=False,
        ),
        sa.Column("outcome", sa.Text),
        sa.Column("result", sa.Text),
    )
    op.create_index(
        "calls_waiting_for_child",
        "calls",
        ["child_id"],
        unique=True,
        postgresql_where=sa.text("outcome IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("calls")
