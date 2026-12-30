"""Keep a file that was removed until its time is over."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0050"
down_revision = "0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("files", sa.Column("removed_at", sa.DateTime(timezone=True)))
    op.add_column("files", sa.Column("removal", sa.Uuid))
    op.create_check_constraint(
        "files_removed_together",
        "files",
        "(removed_at IS NULL) = (removal IS NULL)",
    )
    # A name that was removed is free for another file.
    op.drop_constraint("files_version", "files", type_="unique")
    op.create_index(
        "files_version",
        "files",
        ["project_id", "name", "version"],
        unique=True,
        postgresql_where=sa.text("removed_at IS NULL"),
    )


def downgrade() -> None:
    # The tables before this step know no removed file. Its name can be taken.
    op.execute("DELETE FROM files WHERE removed_at IS NOT NULL")
    op.drop_index("files_version", "files")
    op.create_unique_constraint(
        "files_version", "files", ["project_id", "name", "version"]
    )
    op.drop_constraint("files_removed_together", "files", type_="check")
    op.drop_column("files", "removal")
    op.drop_column("files", "removed_at")
