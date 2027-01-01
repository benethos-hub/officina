"""The tables of the files, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE file_removals (
        id uuid PRIMARY KEY,
        project_id uuid NOT NULL REFERENCES projects (id),
        removed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        removed_by text NOT NULL
            CHECK (removed_by IN ('person', 'coordinator', 'server')),
        removed_by_user_id uuid,
        CONSTRAINT file_removals_user_check
            CHECK ((removed_by = 'person') = (removed_by_user_id IS NOT NULL))
    )
    """,
    "CREATE INDEX ON file_removals (project_id, removed_at)",
    """
    CREATE TABLE files (
        id uuid PRIMARY KEY,
        project_id uuid REFERENCES projects (id),
        chat_id uuid REFERENCES threads (id),
        name text NOT NULL,
        belongs_to text NOT NULL CHECK (belongs_to IN ('attachments', 'results')),
        version bigint,
        size bigint NOT NULL,
        run_id uuid REFERENCES runs (id),
        copy_of text,
        saved_by_user_id uuid,
        saved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        removal_id uuid REFERENCES file_removals (id) ON DELETE CASCADE,
        CONSTRAINT files_place_check
            CHECK (CASE
                WHEN project_id IS NOT NULL THEN chat_id IS NULL
                WHEN chat_id IS NOT NULL THEN version IS NOT NULL AND removal_id IS NULL
                ELSE saved_by_user_id IS NOT NULL AND version IS NULL
                    AND removal_id IS NULL
                END),
        CONSTRAINT files_author_check CHECK (num_nonnulls(run_id, saved_by_user_id) = 1)
    )
    """,
    """
    CREATE UNIQUE INDEX files_version_key ON files (project_id, name, version)
    WHERE removal_id IS NULL
    """,
    """
    CREATE UNIQUE INDEX files_chat_name_key ON files (chat_id, name)
    WHERE chat_id IS NOT NULL
    """,
    "CREATE INDEX ON files (project_id)",
    "CREATE INDEX ON files (run_id)",
    "CREATE INDEX ON files (removal_id)",
    """
    CREATE INDEX files_waiting_idx ON files (saved_by_user_id)
    WHERE project_id IS NULL AND chat_id IS NULL
    """,
    """
    CREATE TABLE given_files (
        file_id uuid PRIMARY KEY REFERENCES files (id) ON DELETE CASCADE,
        run_id uuid NOT NULL REFERENCES runs (id),
        place bigint NOT NULL,
        named_before text,
        UNIQUE (run_id, place)
    )
    """,
    """
    CREATE TABLE file_parts (
        file_id uuid NOT NULL REFERENCES files (id) ON DELETE CASCADE,
        number bigint NOT NULL,
        content bytea NOT NULL,
        PRIMARY KEY (file_id, number)
    )
    """,
)
