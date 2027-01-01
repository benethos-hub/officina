"""The tables of the memory, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE points (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        level text NOT NULL,
        project_id uuid REFERENCES projects (id),
        thread_id uuid REFERENCES threads (id),
        agent_id uuid REFERENCES agents (id),
        turn bigint,
        kind text NOT NULL,
        text text NOT NULL,
        line text NOT NULL,
        reason text NOT NULL,
        evidence jsonb NOT NULL,
        state text NOT NULL,
        outcome text,
        outcome_reason text NOT NULL,
        found_by uuid REFERENCES agents (id),
        made_from bigint REFERENCES points (id) ON DELETE SET NULL,
        corrects bigint REFERENCES points (id) ON DELETE SET NULL,
        pinned boolean NOT NULL,
        replaced_by bigint REFERENCES points (id) ON DELETE SET NULL,
        original_removed boolean NOT NULL,
        for_person boolean NOT NULL,
        question text,
        against bigint REFERENCES points (id) ON DELETE SET NULL,
        against_instructions boolean NOT NULL,
        told_in uuid REFERENCES runs (id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp()
    )
    """,
    "CREATE INDEX ON points (project_id, level, state)",
    "CREATE INDEX ON points (thread_id)",
    "CREATE INDEX ON points (agent_id)",
    "CREATE INDEX ON points (made_from)",
    "CREATE INDEX ON points (corrects)",
    "CREATE INDEX ON points (replaced_by)",
    "CREATE INDEX ON points (against)",
    """
    CREATE TABLE point_changes (
        position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        point_id bigint NOT NULL REFERENCES points (id) ON DELETE CASCADE,
        decision uuid NOT NULL,
        what text NOT NULL,
        by text NOT NULL,
        by_id uuid,
        agent_id uuid REFERENCES agents (id),
        run_id uuid REFERENCES runs (id),
        reason text NOT NULL,
        before jsonb NOT NULL,
        time timestamptz NOT NULL DEFAULT clock_timestamp()
    )
    """,
    "CREATE INDEX ON point_changes (point_id, position)",
    "CREATE INDEX ON point_changes (decision)",
    """
    CREATE TABLE directories (
        project_id uuid PRIMARY KEY REFERENCES projects (id),
        asked_to bigint NOT NULL,
        text text,
        subjects jsonb,
        reaches_to bigint,
        run_id uuid REFERENCES runs (id),
        written_at timestamptz
    )
    """,
)
