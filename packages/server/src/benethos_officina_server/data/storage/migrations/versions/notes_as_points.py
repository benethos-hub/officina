"""Move the notes of the coordinators into the memory.

A note is a point at the level of the console from now on. Its old name becomes its
first line. The stored agent types lose the tools that are gone.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

_GONE = ("list_notes", "read_note", "remove_note")


def upgrade() -> None:
    connection = op.get_bind()
    notes = connection.execute(
        sa.text(
            "SELECT thread_id, project_id, name, text, written_by, written_at"
            " FROM notes JOIN threads ON threads.id = thread_id"
            " ORDER BY written_at, name"
        )
    ).all()
    # One after the other, so that the numbers follow the time.
    for note in notes:
        connection.execute(
            sa.text(_MOVE),
            {
                "thread_id": note.thread_id,
                "project_id": note.project_id,
                "text": f"{note.name}\n{note.text}",
                "by": note.written_by,
                "time": note.written_at,
            },
        )
    op.drop_table("notes")
    # An agent that still works has its type as it was when it began.
    for tool in _GONE:
        connection.execute(
            sa.text(
                "UPDATE agents SET type = jsonb_set(type, '{tools}',"
                " (type -> 'tools') - CAST(:tool AS text))"
                " WHERE type -> 'tools' @> to_jsonb(CAST(:tool AS text))"
            ),
            {"tool": tool},
        )


def downgrade() -> None:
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
    op.execute(_MOVE_BACK)
    op.execute("DELETE FROM points WHERE level = 'thread' AND kind = 'note'")


_MOVE = """
WITH moved AS (
    INSERT INTO points (
        level, project_id, thread_id, kind, text, reason, evidence, state,
        outcome_reason, pinned, original_removed, for_person, against_instructions,
        created_at
    ) VALUES (
        'thread', :project_id, :thread_id, 'note', :text, '', '[]', 'in_use',
        '', false, false, false, false, :time
    ) RETURNING id
)
INSERT INTO point_changes (point_id, decision, what, by, reason, before, time)
SELECT id, gen_random_uuid(), 'written', :by, '', '{"state": "taken_back"}', :time
FROM moved
"""
# The names from before stand in the first line of the texts.
_MOVE_BACK = """
INSERT INTO notes (thread_id, name, text, written_by, written_at)
SELECT DISTINCT ON (points.id)
    points.thread_id, 'note-' || points.id, points.text,
    CASE WHEN by = 'person' THEN 'person' ELSE 'coordinator' END, time
FROM points JOIN point_changes ON point_id = points.id
WHERE level = 'thread' AND kind = 'note' AND state = 'in_use'
ORDER BY points.id, position DESC
"""
