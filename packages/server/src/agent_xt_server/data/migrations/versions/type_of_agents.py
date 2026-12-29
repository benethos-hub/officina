"""Store the whole type with an agent, not only its name and its model.

A file that changes later then does not change an agent that is under way.
An agent from before gets the one type there was.
"""

from __future__ import annotations

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE agents ALTER COLUMN type TYPE jsonb USING jsonb_build_object(
            'name', type,
            'description', 'An agent from before the types had files.',
            'model', model,
            'tools', jsonb_build_array('read_file'),
            'spawns', '[]'::jsonb,
            'adviser', NULL,
            'instructions', 'You work on one task and answer with its result.'
        )
        """
    )
    op.drop_column("agents", "model")


def downgrade() -> None:
    op.execute("ALTER TABLE agents ADD COLUMN model text")
    op.execute("UPDATE agents SET model = type ->> 'model'")
    op.execute("ALTER TABLE agents ALTER COLUMN model SET NOT NULL")
    op.execute("ALTER TABLE agents ALTER COLUMN type TYPE text USING type ->> 'name'")
