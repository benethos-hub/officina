"""Let a file go along with a text, also in a chat."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0054"
down_revision = "0060"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("files", "project_id", nullable=True)
    op.add_column("files", sa.Column("chat_id", sa.Uuid))
    op.create_foreign_key("files_chat", "files", "threads", ["chat_id"], ["id"])
    op.create_check_constraint(
        "files_in_one_place", "files", "project_id IS NULL OR chat_id IS NULL"
    )
    op.create_index(
        "files_version_in_chat",
        "files",
        ["chat_id", "name", "version"],
        unique=True,
        postgresql_where=sa.text("chat_id IS NOT NULL"),
    )
    op.create_table(
        "files_of_texts",
        sa.Column(
            "file_id",
            sa.Uuid,
            sa.ForeignKey("files.id", name="files_of_texts_file", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "run_id",
            sa.Uuid,
            sa.ForeignKey("runs.id", name="files_of_texts_run"),
            nullable=False,
        ),
        sa.Column("place", sa.BigInteger, nullable=False),
        sa.Column("named_before", sa.Text),
    )
    op.create_index("ix_files_of_texts_run_id", "files_of_texts", ["run_id"])


def downgrade() -> None:
    op.drop_table("files_of_texts")
    # The tables before this step know no file without a project.
    op.execute("DELETE FROM files WHERE project_id IS NULL")
    op.drop_index("files_version_in_chat", "files")
    op.drop_constraint("files_in_one_place", "files", type_="check")
    op.drop_constraint("files_chat", "files", type_="foreignkey")
    op.drop_column("files", "chat_id")
    op.alter_column("files", "project_id", nullable=False)
