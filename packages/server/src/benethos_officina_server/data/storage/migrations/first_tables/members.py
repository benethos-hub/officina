"""The tables of who has access, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE project_members (
        project_id uuid NOT NULL REFERENCES projects (id),
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        access text NOT NULL CHECK (access IN ('read', 'write')),
        shared_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY (project_id, user_id)
    )
    """,
    "CREATE INDEX ON project_members (user_id)",
    """
    CREATE TABLE chat_members (
        chat_id uuid NOT NULL REFERENCES threads (id),
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        access text NOT NULL CHECK (access IN ('read', 'write')),
        shared_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY (chat_id, user_id)
    )
    """,
    "CREATE INDEX ON chat_members (user_id)",
)
