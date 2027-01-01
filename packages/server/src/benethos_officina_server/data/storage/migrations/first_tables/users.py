"""The tables of the users, as the first revision makes them."""

from __future__ import annotations

from typing import Final

STATEMENTS: Final = (
    """
    CREATE TABLE users (
        id uuid PRIMARY KEY,
        name text NOT NULL,
        name_key text NOT NULL UNIQUE,
        role text NOT NULL CHECK (role IN ('administrator', 'user')),
        active boolean NOT NULL,
        password_hash text NOT NULL,
        one_time_ends_at timestamptz,
        password_set_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        last_sign_in_at timestamptz,
        text_for_agents text NOT NULL DEFAULT '',
        CONSTRAINT users_password_check
            CHECK ((one_time_ends_at IS NULL) <> (password_set_at IS NULL))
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
    CREATE TABLE code_apps (
        id uuid PRIMARY KEY,
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        name text NOT NULL,
        sealed_secret bytea NOT NULL,
        last_step bigint NOT NULL,
        added_at timestamptz NOT NULL,
        used_at timestamptz
    )
    """,
    "CREATE INDEX ON code_apps (user_id)",
    """
    CREATE TABLE passkey_devices (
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
    "CREATE INDEX ON passkey_devices (user_id)",
    """
    CREATE TABLE recovery_codes (
        user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        code_hash bytea NOT NULL,
        PRIMARY KEY (user_id, code_hash)
    )
    """,
    """
    CREATE TABLE sign_ins (
        position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        happened_at timestamptz NOT NULL,
        what text NOT NULL
            CHECK (what IN ('signed_in', 'refused', 'password_changed',
                'one_time_password_given', 'factor_added', 'factor_removed',
                'factors_taken_away', 'recovery_code_used', 'recovery_codes_made',
                'token_made', 'token_removed', 'user_made', 'renamed',
                'made_administrator', 'removed_as_administrator', 'switched_off',
                'switched_on', 'sessions_ended', 'tokens_ended', 'user_removed')),
        address text NOT NULL,
        user_id uuid,
        by_user_id uuid,
        about text
    )
    """,
    "CREATE INDEX ON sign_ins (happened_at)",
    "CREATE INDEX ON sign_ins (user_id, position)",
)
