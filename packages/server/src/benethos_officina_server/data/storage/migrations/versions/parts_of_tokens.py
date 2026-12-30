"""Give the stored answers of models the fields that the contract 5 added."""

from __future__ import annotations

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

_ADDED = ("cache_read_tokens", "cache_write_tokens", "thinking_tokens")


def upgrade() -> None:
    for field in _ADDED:
        op.execute(
            f"UPDATE events SET data = jsonb_set(data, '{{{field}}}', 'null')"
            " WHERE kind = 'model_responded'"
        )


def downgrade() -> None:
    for field in _ADDED:
        op.execute(
            f"UPDATE events SET data = data - '{field}' WHERE kind = 'model_responded'"
        )
