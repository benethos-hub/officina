"""Make all tables. It is the first revision, so none lies before it."""

from __future__ import annotations

from alembic import op

from benethos_officina_server.data.storage.migrations.first_tables import (
    files,
    members,
    memory,
    projects,
    threads,
    users,
)

revision = "1023"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A table comes after those that it refers to.
    for subject in (users, projects, threads, members, files, memory):
        for statement in subject.STATEMENTS:
            op.execute(statement)
