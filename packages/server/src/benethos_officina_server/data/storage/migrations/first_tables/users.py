"""The tables of the users, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE users (
        id uuid PRIMARY KEY,
        name text NOT NULL,
        name_key text NOT NULL UNIQUE,
        administrator boolean NOT NULL,
        active boolean NOT NULL,
        password text NOT NULL,
        one_time_until timestamptz,
        password_set_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        last_sign_in_at timestamptz,
        text text NOT NULL DEFAULT '',
        CONSTRAINT users_password_check
            CHECK ((one_time_until IS NULL) <> (password_set_at IS NULL))
    )
    """,
    """
    CREATE TABLE sessions (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        secret_hash bytea NOT NULL UNIQUE,
        browser text NOT NULL,
        begun_at timestamptz NOT NULL,
        used_at timestamptz NOT NULL
    )
    """,
    "CREATE INDEX ON sessions (user_id)",
    """
    CREATE TABLE tokens (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        name text NOT NULL,
        value_hash bytea NOT NULL UNIQUE,
        made_at timestamptz NOT NULL,
        ends_at timestamptz NOT NULL,
        used_at timestamptz
    )
    """,
    "CREATE INDEX ON tokens (user_id)",
    """
    CREATE TABLE apps (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        name text NOT NULL,
        secret bytea NOT NULL,
        last_step bigint NOT NULL,
        added_at timestamptz NOT NULL,
        used_at timestamptz
    )
    """,
    "CREATE INDEX ON apps (user_id)",
    """
    CREATE TABLE devices (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        name text NOT NULL,
        place text NOT NULL,
        credential_id bytea NOT NULL UNIQUE,
        credential bytea NOT NULL,
        counter bigint NOT NULL,
        added_at timestamptz NOT NULL,
        used_at timestamptz
    )
    """,
    "CREATE INDEX ON devices (user_id)",
    """
    CREATE TABLE recovery_codes (
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        code_hash bytea NOT NULL,
        PRIMARY KEY (user_id, code_hash)
    )
    """,
    """
    CREATE TABLE sign_ins (
        number bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        time timestamptz NOT NULL,
        kind text NOT NULL
            CHECK (kind IN ('signed_in', 'refused', 'password_changed',
                'one_time_password_given', 'factor_added', 'factor_removed',
                'factors_taken_away', 'recovery_code_used', 'recovery_codes_made',
                'token_made', 'token_removed', 'user_made', 'renamed',
                'made_administrator', 'mark_taken', 'switched_off', 'switched_on',
                'sessions_ended', 'tokens_ended', 'user_removed')),
        address text NOT NULL,
        user_id uuid,
        by_id uuid,
        about text
    )
    """,
    "CREATE INDEX ON sign_ins (time)",
    "CREATE INDEX ON sign_ins (user_id, number)",
)
