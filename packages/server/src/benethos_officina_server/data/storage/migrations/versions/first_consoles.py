"""Give a console to every project from before."""

from __future__ import annotations

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The short form is the first one that no thread of the project has.
    op.execute(
        "INSERT INTO threads (id, project_id, title, short, kind, opened_by, state,"
        " notice_runs)"
        " SELECT gen_random_uuid(), projects.id, 'Console', ("
        "  SELECT one.short FROM (SELECT number, 'console' ||"
        "   CASE number WHEN 1 THEN '' ELSE '-' || number END AS short"
        "   FROM generate_series(1, 1 + (SELECT count(*) FROM threads"
        "    WHERE project_id = projects.id)) AS number) AS one"
        "  WHERE NOT EXISTS (SELECT FROM threads WHERE project_id = projects.id"
        "   AND threads.short = one.short) ORDER BY one.number LIMIT 1),"
        " 'console', 'server', 'open', 0 FROM projects"
        " WHERE NOT EXISTS (SELECT FROM threads"
        "  WHERE project_id = projects.id AND kind = 'console')"
    )


def downgrade() -> None:
    """Leave the consoles. Runs may stand in them, and the kind goes with 0021."""
