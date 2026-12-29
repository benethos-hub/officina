"""Create what the console of a project needs."""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

# What the rows from before get. The columns keep no default.
_NEW: dict[str, list[tuple[str, Any, str]]] = {
    "projects": [
        ("notices", sa.Boolean, "true"),
        ("threads_at_work", sa.BigInteger, "3"),
        ("papers", JSONB, "'[]'"),
        ("results", sa.Text, "'auto'"),
        ("questions", sa.Text, "'auto'"),
    ],
    "threads": [
        ("kind", sa.Text, "'work'"),
        ("opened_by", sa.Text, "'person'"),
        ("notice_runs", sa.BigInteger, "0"),
    ],
    "runs": [("entered_by", sa.Text, "'person'")],
}


def upgrade() -> None:
    op.add_column("projects", sa.Column("coordinator", sa.Text))
    op.add_column("projects", sa.Column("coordinator_model", sa.Text))
    op.add_column("threads", sa.Column("held_for", sa.Text))
    op.execute("UPDATE threads SET held_for = 'failure' WHERE held_by IS NOT NULL")
    for table, columns in _NEW.items():
        for name, kind, value in columns:
            column = sa.Column(
                name, kind, nullable=False, server_default=sa.text(value)
            )
            op.add_column(table, column)
            op.alter_column(table, name, server_default=None)
    op.create_index(
        "threads_console_of_project",
        "threads",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'console'"),
    )
    _create_tables()


def _create_tables() -> None:
    op.create_table(
        "notices",
        sa.Column(
            "position", sa.BigInteger, sa.Identity(always=True), primary_key=True
        ),
        sa.Column(
            "run_id",
            sa.Uuid,
            sa.ForeignKey("runs.id", name="notices_run"),
            nullable=False,
        ),
        sa.Column(
            "thread_id",
            sa.Uuid,
            sa.ForeignKey("threads.id", name="notices_thread"),
            nullable=False,
        ),
        sa.Column(
            "about",
            sa.Uuid,
            sa.ForeignKey("runs.id", name="notices_about"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column(
            "time",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
    )
    op.create_index("notices_of_run", "notices", ["run_id", "position"])
    op.create_table(
        "notes",
        sa.Column(
            "thread_id",
            sa.Uuid,
            sa.ForeignKey("threads.id", name="notes_thread"),
            primary_key=True,
        ),
        sa.Column("name", sa.Text, primary_key=True),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("written_by", sa.Text, nullable=False),
        sa.Column(
            "written_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_table(
        "answered_requests",
        sa.Column(
            "agent_id",
            sa.Uuid,
            sa.ForeignKey("agents.id", name="answered_requests_agent"),
            primary_key=True,
        ),
        sa.Column("step", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("call_id", sa.Text, primary_key=True),
        sa.Column("request", JSONB, nullable=False),
        sa.Column("answer", JSONB, nullable=False),
    )


def downgrade() -> None:
    for table in ("answered_requests", "notes", "notices"):
        op.drop_table(table)
    op.drop_index("threads_console_of_project", "threads")
    op.drop_column("threads", "held_for")
    op.drop_column("projects", "coordinator_model")
    op.drop_column("projects", "coordinator")
    for table, columns in _NEW.items():
        for name, _, _ in columns:
            op.drop_column(table, name)
