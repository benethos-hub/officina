"""The tables of the projects, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE projects (
        id uuid PRIMARY KEY,
        name text NOT NULL,
        description text NOT NULL,
        instructions text NOT NULL,
        repository text,
        makes_repository boolean NOT NULL,
        start_branch text,
        remote text,
        git_server text CHECK (git_server IN ('forgejo', 'gitea', 'gitlab', 'github')),
        lasting_branches boolean NOT NULL,
        moves_start boolean NOT NULL,
        coordinator text,
        coordinator_model text,
        notices boolean NOT NULL,
        threads_at_work bigint NOT NULL,
        papers jsonb NOT NULL,
        results text NOT NULL CHECK (results IN ('manual', 'auto', 'ai')),
        questions text NOT NULL CHECK (questions IN ('manual', 'auto', 'ai')),
        memory text NOT NULL CHECK (memory IN ('manual', 'auto')),
        pinned_size bigint NOT NULL,
        thread_points_size bigint NOT NULL,
        directory_size bigint NOT NULL,
        archive_size bigint NOT NULL,
        files_at text NOT NULL CHECK (files_at IN ('server', 'disk')),
        folders jsonb NOT NULL,
        links jsonb NOT NULL,
        skills jsonb NOT NULL,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        archived_at timestamptz,
        CONSTRAINT projects_made_repository_check
            CHECK (NOT makes_repository OR (repository IS NOT NULL AND remote IS NULL
                AND moves_start)),
        CONSTRAINT projects_remote_check
            CHECK (remote IS NULL OR repository IS NOT NULL),
        CONSTRAINT projects_git_server_of_remote_check
            CHECK (git_server IS NULL OR remote IS NOT NULL)
    )
    """,
    """
    CREATE UNIQUE INDEX projects_name_key ON projects (name)
    WHERE archived_at IS NULL
    """,
    """
    CREATE TABLE settings_for_all (
        is_only boolean PRIMARY KEY,
        writing_rules text NOT NULL,
        answer_language text NOT NULL,
        new_project jsonb NOT NULL,
        by_id uuid,
        changed_at timestamptz,
        CONSTRAINT settings_for_all_only_check CHECK (is_only)
    )
    """,
    """
    CREATE TABLE credentials (
        project_id uuid PRIMARY KEY REFERENCES projects (id),
        sealed bytea NOT NULL,
        by_id uuid NOT NULL
    )
    """,
    """
    CREATE TABLE project_changes (
        number bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        project_id uuid NOT NULL REFERENCES projects (id),
        time timestamptz NOT NULL DEFAULT clock_timestamp(),
        by_id uuid NOT NULL,
        what text NOT NULL
            CHECK (what IN ('entered', 'changed', 'archived', 'taken_back',
                'folder_added', 'folder_removed', 'link_added', 'link_changed',
                'link_removed', 'credential_set', 'credential_removed', 'file_removed',
                'file_brought_back', 'file_deleted', 'archive_cleared', 'chat_taken_in',
                'repository_packed', 'result_asked_for')),
        about jsonb NOT NULL
    )
    """,
    "CREATE INDEX ON project_changes (project_id, number)",
    """
    CREATE TABLE repository_packs (
        id uuid PRIMARY KEY,
        project_id uuid NOT NULL UNIQUE REFERENCES projects (id),
        state text NOT NULL CHECK (state IN ('waiting', 'packing', 'ready', 'failed')),
        attempt bigint NOT NULL,
        asked_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        published_at timestamptz,
        commit text,
        committed_at timestamptz,
        branch text,
        size bigint,
        left_out jsonb NOT NULL,
        more_left_out bigint NOT NULL,
        reason text,
        CONSTRAINT repository_packs_failed_check
            CHECK ((state = 'failed') = (reason IS NOT NULL))
    )
    """,
    """
    CREATE TABLE repository_pack_parts (
        pack_id uuid NOT NULL REFERENCES repository_packs (id) ON DELETE CASCADE,
        number bigint NOT NULL,
        content bytea NOT NULL,
        PRIMARY KEY (pack_id, number)
    )
    """,
)
