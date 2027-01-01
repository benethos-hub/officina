"""The tables of the memory, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE points (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        level text NOT NULL CHECK (level IN ('agent', 'thread', 'project')),
        project_id uuid NOT NULL REFERENCES projects (id),
        thread_id uuid REFERENCES threads (id),
        agent_id uuid REFERENCES agents (id),
        turn bigint,
        kind text NOT NULL
            CHECK (kind IN ('decision', 'fact', 'convention', 'warning', 'question',
                'finding', 'note')),
        text text NOT NULL,
        line text NOT NULL,
        reason text NOT NULL,
        evidence jsonb NOT NULL,
        state text NOT NULL
            CHECK (state IN ('in_use', 'taken_back', 'out_of_date', 'offered',
                'left_out', 'blocked')),
        outcome text CHECK (outcome IN ('open', 'settled', 'dropped')),
        outcome_reason text NOT NULL,
        found_by_agent_id uuid REFERENCES agents (id),
        made_from_point_id bigint REFERENCES points (id) ON DELETE SET NULL,
        corrects_point_id bigint REFERENCES points (id) ON DELETE SET NULL,
        pinned boolean NOT NULL,
        replaced_by_point_id bigint REFERENCES points (id) ON DELETE SET NULL,
        original_removed boolean NOT NULL,
        for_person boolean NOT NULL,
        question text,
        against_point_id bigint REFERENCES points (id) ON DELETE SET NULL,
        against_instructions boolean NOT NULL,
        told_in_run_id uuid REFERENCES runs (id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        size bigint
            GENERATED ALWAYS AS (coalesce(octet_length(text), 0) +
                coalesce(octet_length(line), 0) + coalesce(octet_length(reason), 0) +
                coalesce(octet_length(evidence::text), 0) +
                coalesce(octet_length(outcome_reason), 0) +
                coalesce(octet_length(question), 0)) STORED NOT NULL,
        CONSTRAINT points_place_check
            CHECK (CASE level
                WHEN 'agent' THEN agent_id IS NOT NULL AND thread_id IS NOT NULL
                WHEN 'thread' THEN agent_id IS NULL AND thread_id IS NOT NULL
                ELSE agent_id IS NULL AND thread_id IS NULL
                END),
        CONSTRAINT points_finding_check
            CHECK ((kind = 'finding') = (outcome IS NOT NULL)),
        CONSTRAINT points_note_check CHECK (kind <> 'note' OR level = 'thread'),
        CONSTRAINT points_pin_check
            CHECK (NOT pinned OR (level = 'project' AND state = 'in_use'))
    )
    """,
    "CREATE INDEX ON points (project_id, level, state)",
    "CREATE INDEX ON points (thread_id)",
    "CREATE INDEX ON points (agent_id)",
    "CREATE INDEX ON points (made_from_point_id)",
    "CREATE INDEX ON points (corrects_point_id)",
    "CREATE INDEX ON points (replaced_by_point_id)",
    "CREATE INDEX ON points (against_point_id)",
    """
    CREATE INDEX points_told_in_idx ON points (told_in_run_id)
    WHERE told_in_run_id IS NOT NULL
    """,
    """
    CREATE TABLE point_changes (
        position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        point_id bigint NOT NULL REFERENCES points (id) ON DELETE CASCADE,
        decision_id uuid NOT NULL,
        what text NOT NULL
            CHECK (what IN ('marked', 'written', 'taken_in', 'handed_on', 'offered',
                'reworded', 'taken_back', 'left', 'outcome_set', 'put_to_use',
                'left_out', 'replaced', 'out_of_date', 'blocked', 'pinned', 'unpinned',
                'asked', 'undone', 'original_removed')),
        by text NOT NULL CHECK (by IN ('agent', 'coordinator', 'person', 'server')),
        by_user_id uuid,
        agent_id uuid REFERENCES agents (id),
        run_id uuid REFERENCES runs (id),
        reason text NOT NULL,
        before jsonb NOT NULL,
        happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        size bigint
            GENERATED ALWAYS AS (coalesce(octet_length(reason), 0) +
                coalesce(octet_length(before::text), 0)) STORED NOT NULL,
        CONSTRAINT point_changes_user_check
            CHECK ((by = 'person') = (by_user_id IS NOT NULL))
    )
    """,
    """
    CREATE INDEX point_changes_point_id_position_idx
    ON point_changes (point_id, position) INCLUDE (size)
    """,
    "CREATE INDEX ON point_changes (decision_id)",
    """
    CREATE TABLE memory_directories (
        project_id uuid PRIMARY KEY REFERENCES projects (id),
        asked_to bigint NOT NULL,
        text text,
        subjects jsonb,
        reaches_to bigint,
        run_id uuid REFERENCES runs (id),
        written_at timestamptz,
        CONSTRAINT memory_directories_written_check
            CHECK (num_nulls(text, subjects, reaches_to, run_id, written_at) IN (0, 5))
    )
    """,
)
