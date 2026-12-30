"""Keep which run of a console was told of a point, and whether a result was taken."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    key = sa.ForeignKey("runs.id", name="points_told_in")
    op.add_column("points", sa.Column("told_in", sa.Uuid, key))
    op.add_column("threads", sa.Column("result_taken", sa.Boolean))
    # Where the project moves its start, a result that nobody asked for was given up.
    # Elsewhere nobody can say it any more.
    op.execute(
        "UPDATE threads SET result_taken = false FROM projects"
        " WHERE projects.id = threads.project_id"
        " AND (projects.moves_start OR projects.makes_repository)"
        " AND threads.result_state = 'not_asked'"
    )
    op.execute(
        "UPDATE threads SET result_taken = true WHERE result_state <> 'not_asked'"
    )


def downgrade() -> None:
    op.drop_column("threads", "result_taken")
    op.drop_column("points", "told_in")
