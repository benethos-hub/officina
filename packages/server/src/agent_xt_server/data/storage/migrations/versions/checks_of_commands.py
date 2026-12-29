"""Store the check of an agent, and what each waiting call waits for."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("check", postgresql.JSONB(none_as_null=True)))
    # So far every call waited for a result.
    op.execute(
        "UPDATE events SET data = jsonb_set(data, '{calls}',"
        ' (SELECT jsonb_agg(call || \'{"waits_for": "result"}\' ORDER BY number)'
        " FROM jsonb_array_elements(data -> 'calls')"
        " WITH ORDINALITY AS every_call (call, number)))"
        " WHERE kind = 'agent_waits'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE events SET data = jsonb_set(data, '{calls}',"
        " (SELECT jsonb_agg(call - 'waits_for' ORDER BY number)"
        " FROM jsonb_array_elements(data -> 'calls')"
        " WITH ORDINALITY AS every_call (call, number)))"
        " WHERE kind = 'agent_waits'"
    )
    op.drop_column("agents", "check")
