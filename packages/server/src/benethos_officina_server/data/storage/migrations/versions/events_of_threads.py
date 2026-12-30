"""Give the stored events the fields that the contract 4 added."""

from __future__ import annotations

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_ADDED = {"agent_started": "record", "branch_stored": "thread"}


def upgrade() -> None:
    for kind, field in _ADDED.items():
        op.execute(
            f"UPDATE events SET data = jsonb_set(data, '{{{field}}}', 'null')"
            f" WHERE kind = '{kind}'"
        )


def downgrade() -> None:
    op.execute(
        "DELETE FROM events WHERE kind IN ('message_taken', 'message_not_taken')"
    )
    for kind, field in _ADDED.items():
        op.execute(f"UPDATE events SET data = data - '{field}' WHERE kind = '{kind}'")
