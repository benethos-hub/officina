"""Keep the files of a project, with their versions."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "files",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid,
            sa.ForeignKey("projects.id", name="files_project"),
            nullable=False,
        ),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("version", sa.BigInteger),
        sa.Column("size", sa.BigInteger, nullable=False),
        sa.Column("run_id", sa.Uuid, sa.ForeignKey("runs.id", name="files_run")),
        sa.Column(
            "saved_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("project_id", "name", "version", name="files_version"),
    )
    op.create_table(
        "file_parts",
        sa.Column(
            "file_id",
            sa.Uuid,
            sa.ForeignKey("files.id", name="file_parts_file", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("number", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("content", sa.LargeBinary, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("file_parts")
    op.drop_table("files")
