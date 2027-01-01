"""The tables of the threads and the runs, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE threads (
        id uuid PRIMARY KEY,
        project_id uuid REFERENCES projects (id),
        title text NOT NULL,
        short text NOT NULL,
        kind text NOT NULL CHECK (kind IN ('work', 'console', 'chat', 'upkeep')),
        opened_by text NOT NULL
            CHECK (opened_by IN ('person', 'coordinator', 'server')),
        opened_by_user_id uuid,
        closed_by_user_id uuid,
        state text NOT NULL CHECK (state IN ('open', 'closed')),
        held_by_run_id uuid,
        held_for text CHECK (held_for IN ('failure', 'notices')),
        checked_at timestamptz,
        checked_in_run_id uuid,
        moved_at timestamptz,
        moved_after_place bigint,
        notice_runs bigint NOT NULL,
        branch text,
        opened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE (project_id, short),
        CONSTRAINT threads_project_or_chat_check
            CHECK ((project_id IS NULL) = (kind = 'chat')),
        CONSTRAINT threads_chat_check
            CHECK (kind <> 'chat' OR opened_by_user_id IS NOT NULL),
        CONSTRAINT threads_user_check
            CHECK ((opened_by = 'person') = (opened_by_user_id IS NOT NULL)),
        CONSTRAINT threads_held_check
            CHECK ((held_by_run_id IS NULL) = (held_for IS NULL)),
        CONSTRAINT threads_checked_check
            CHECK ((checked_at IS NULL) = (checked_in_run_id IS NULL)),
        CONSTRAINT threads_moved_check
            CHECK ((moved_at IS NULL) = (moved_after_place IS NULL))
    )
    """,
    """
    CREATE UNIQUE INDEX threads_console_key ON threads (project_id)
    WHERE kind = 'console'
    """,
    """
    CREATE UNIQUE INDEX threads_upkeep_key ON threads (project_id)
    WHERE kind = 'upkeep'
    """,
    "CREATE INDEX threads_list_idx ON threads (project_id, opened_at DESC, id)",
    "CREATE INDEX threads_chats_idx ON threads (opened_by_user_id) WHERE kind = 'chat'",
    """
    CREATE TABLE thread_results (
        position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        thread_id uuid NOT NULL REFERENCES threads (id) ON DELETE CASCADE,
        counts_to_place bigint,
        state text NOT NULL
            CHECK (state IN ('not_asked', 'waiting', 'joining', 'brought_in', 'beside',
                'in_use', 'nothing', 'failed', 'requesting', 'requested', 'pushed',
                'not_requested')),
        taken boolean NOT NULL,
        confirmed_by_user_id uuid,
        commit text,
        start_branch text,
        reason text
            CHECK (reason IN ('no_agent', 'not_finished', 'gave_up', 'tests_failed',
                'work_missing', 'refused', 'unsure', 'moved_again', 'no_request',
                'not_pushed', 'remote_silent', 'made_before', 'target_refused',
                'confirmed_before')),
        said text,
        request_number bigint,
        request_address text,
        asked_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE NULLS NOT DISTINCT (thread_id, counts_to_place),
        CONSTRAINT thread_results_request_check
            CHECK ((request_number IS NULL) = (request_address IS NULL))
    )
    """,
    """
    CREATE TABLE runs (
        id uuid PRIMARY KEY,
        task text NOT NULL,
        state text NOT NULL
            CHECK (state IN ('waiting', 'opened', 'running', 'finished', 'failed',
                'stopped')),
        entered_by text NOT NULL
            CHECK (entered_by IN ('person', 'coordinator', 'server')),
        entered_by_user_id uuid,
        stopped_by_user_id uuid,
        thread_id uuid NOT NULL REFERENCES threads (id),
        place bigint NOT NULL,
        start_branch text,
        start_commit text,
        remote_branch text,
        remote_commit text,
        branch text,
        commit text,
        folds_to bigint,
        keep text,
        summary text,
        purpose text
            CHECK (purpose IN ('joining', 'check', 'directory', 'request_to_merge')),
        opened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE (thread_id, place),
        CONSTRAINT runs_user_check
            CHECK ((entered_by = 'person') = (entered_by_user_id IS NOT NULL)),
        CONSTRAINT runs_work_check CHECK ((branch IS NULL) = (commit IS NULL)),
        CONSTRAINT runs_keep_check CHECK (keep IS NULL OR folds_to IS NOT NULL)
    )
    """,
    """
    CREATE INDEX runs_unfinished_idx ON runs (thread_id, place)
    WHERE state IN ('waiting', 'opened', 'running')
    """,
    "ALTER TABLE threads ADD FOREIGN KEY (held_by_run_id) REFERENCES runs (id)",
    "ALTER TABLE threads ADD FOREIGN KEY (checked_in_run_id) REFERENCES runs (id)",
    """
    CREATE TABLE catalog_entries (
        id uuid PRIMARY KEY,
        kind text NOT NULL CHECK (kind IN ('agent_type', 'workflow', 'check')),
        name text NOT NULL,
        content jsonb NOT NULL
    )
    """,
    """
    CREATE TABLE agents (
        id uuid PRIMARY KEY,
        run_id uuid NOT NULL REFERENCES runs (id),
        parent_id uuid REFERENCES agents (id),
        type_id uuid NOT NULL REFERENCES catalog_entries (id),
        workflow_id uuid REFERENCES catalog_entries (id),
        check_id uuid REFERENCES catalog_entries (id),
        workplace_owner_id uuid REFERENCES agents (id),
        workplace_origin_id uuid REFERENCES agents (id),
        workplace_has_copy boolean,
        workplace_start_commit text,
        workplace_keeps_work boolean,
        task text NOT NULL,
        state text NOT NULL
            CHECK (state IN ('ready', 'working', 'waiting', 'paused', 'finished',
                'failed', 'stopped')),
        turn bigint NOT NULL,
        turn_request_id uuid,
        lost_turns bigint NOT NULL,
        went_on text
            CHECK (went_on IN ('worker_lost', 'worker_stopped', 'results',
                'pause_over')),
        pause_reason text
            CHECK (pause_reason IN ('provider_away', 'money', 'key', 'model')),
        paused_at timestamptz,
        goes_on_at timestamptz,
        went_on_by_user_id uuid,
        input_tokens bigint NOT NULL,
        output_tokens bigint NOT NULL,
        context_tokens bigint,
        context_window bigint,
        compacts_at_tokens bigint,
        wish_id uuid,
        wish_keep text,
        wish_asked_at timestamptz,
        wish_begun boolean,
        wish_by_user_id uuid,
        branch text,
        commit text,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE (run_id, id),
        CONSTRAINT agents_pause_check
            CHECK ((pause_reason IS NULL) = (paused_at IS NULL) AND (state <> 'paused'
                OR pause_reason IS NOT NULL) AND (goes_on_at IS NOT NULL) = (state =
                'paused' AND pause_reason = 'provider_away')),
        CONSTRAINT agents_wish_check
            CHECK (num_nulls(wish_id, wish_asked_at, wish_begun, wish_by_user_id) IN (0,
                4) AND (wish_keep IS NULL OR wish_id IS NOT NULL)),
        CONSTRAINT agents_work_check CHECK ((branch IS NULL) = (commit IS NULL)),
        CONSTRAINT agents_workplace_check
            CHECK (num_nulls(workplace_owner_id, workplace_has_copy,
                workplace_keeps_work) IN (0, 3) AND (workplace_owner_id IS NOT NULL OR
                num_nonnulls(workplace_origin_id, workplace_start_commit) = 0))
    )
    """,
    "CREATE UNIQUE INDEX agents_root_key ON agents (run_id) WHERE parent_id IS NULL",
    """
    CREATE INDEX agents_open_idx ON agents (state, goes_on_at, id)
    WHERE (state NOT IN ('finished', 'failed', 'stopped'))
    """,
    """
    CREATE TABLE steps (
        agent_id uuid NOT NULL REFERENCES agents (id),
        number bigint NOT NULL,
        turn bigint NOT NULL,
        message bytea NOT NULL,
        kind text NOT NULL CHECK (kind IN ('message', 'compaction', 'mark')),
        PRIMARY KEY (agent_id, number)
    )
    """,
    "CREATE INDEX steps_marks_idx ON steps (agent_id, number) WHERE kind = 'mark'",
    """
    CREATE TABLE tasks (
        id uuid PRIMARY KEY,
        agent_id uuid NOT NULL REFERENCES agents (id),
        kind text NOT NULL
            CHECK (kind IN ('turn', 'close_copy', 'bring_in', 'remove_reading_copy')),
        ended boolean NOT NULL,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        published_at timestamptz
    )
    """,
    "CREATE INDEX ON tasks (agent_id)",
    "CREATE INDEX tasks_open_idx ON tasks (kind, published_at) WHERE NOT ended",
    """
    CREATE INDEX tasks_to_publish_idx ON tasks (created_at)
    WHERE published_at IS NULL AND NOT ended
    """,
    """
    CREATE TABLE calls (
        agent_id uuid NOT NULL REFERENCES agents (id),
        step bigint NOT NULL,
        call_id text NOT NULL,
        child_id uuid REFERENCES agents (id),
        question text,
        command text,
        reason text,
        outcome text
            CHECK (outcome IN ('finished', 'failed', 'asks', 'answered', 'allowed',
                'refused')),
        result text,
        answered_by_user_id uuid,
        PRIMARY KEY (agent_id, step, call_id),
        CONSTRAINT calls_one_thing_check
            CHECK (num_nonnulls(child_id, question, command) = 1),
        CONSTRAINT calls_ended_check CHECK ((outcome IS NULL) = (result IS NULL))
    )
    """,
    """
    CREATE UNIQUE INDEX calls_open_child_key ON calls (child_id)
    WHERE outcome IS NULL
    """,
    """
    CREATE UNIQUE INDEX calls_open_question_key ON calls (agent_id)
    WHERE question IS NOT NULL AND outcome IS NULL
    """,
    """
    CREATE INDEX calls_waiting_idx ON calls (agent_id)
    WHERE outcome IS NULL AND child_id IS NULL
    """,
    """
    CREATE TABLE person_messages (
        position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        id uuid NOT NULL UNIQUE,
        agent_id uuid NOT NULL REFERENCES agents (id),
        text text NOT NULL,
        written_at timestamptz NOT NULL,
        outcome text CHECK (outcome IN ('taken', 'returned')),
        by_user_id uuid
    )
    """,
    "CREATE INDEX ON person_messages (agent_id, position)",
    """
    CREATE TABLE notices (
        position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        wakes boolean NOT NULL,
        run_id uuid REFERENCES runs (id),
        about_run_id uuid NOT NULL REFERENCES runs (id),
        reason text NOT NULL
            CHECK (reason IN ('finished', 'failed', 'stopped', 'asks', 'stayed_out',
                'not_requested', 'closed')),
        text text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        CONSTRAINT notices_run_check CHECK (run_id IS NOT NULL OR NOT wakes)
    )
    """,
    "CREATE INDEX ON notices (run_id, position)",
    """
    CREATE TABLE answered_requests (
        agent_id uuid NOT NULL REFERENCES agents (id),
        step bigint NOT NULL,
        call_id text NOT NULL,
        request jsonb NOT NULL,
        answer jsonb NOT NULL,
        PRIMARY KEY (agent_id, step, call_id)
    )
    """,
    """
    CREATE TABLE events (
        run_id uuid NOT NULL,
        position bigint GENERATED ALWAYS AS IDENTITY,
        agent_id uuid NOT NULL,
        number bigint NOT NULL,
        id uuid NOT NULL,
        turn bigint NOT NULL,
        happened_at timestamptz NOT NULL,
        kind text NOT NULL,
        data jsonb NOT NULL,
        PRIMARY KEY (run_id, position),
        UNIQUE (agent_id, number),
        FOREIGN KEY (run_id, agent_id) REFERENCES agents (run_id, id)
    )
    """,
    """
    CREATE UNIQUE INDEX events_end_key ON events (agent_id)
    WHERE kind IN ('agent_finished', 'agent_failed')
    """,
    """
    CREATE INDEX events_skill_idx ON events ((data ->> 'skill'), position)
    WHERE kind = 'skill_load_ended'
    """,
)
