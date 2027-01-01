"""The revisions make the tables that the code describes."""

from __future__ import annotations

from pathlib import Path

import psycopg
from sqlalchemy import NullPool, create_engine

from benethos_officina_server.data.storage.address import with_driver
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.data.storage.tables import all_tables

# What PostgreSQL itself says of the columns, the constraints and the indexes.
CATALOGUES = (
    "SELECT table_name, column_name, udt_name, is_nullable, column_default,"
    " identity_generation, generation_expression FROM information_schema.columns"
    " WHERE table_schema = 'public'",
    "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid)"
    " FROM pg_constraint WHERE connamespace = 'public'::regnamespace",
    "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'",
)


def _described(connection: psycopg.Connection) -> set[tuple[object, ...]]:
    """Return all that a database says of its tables, but for the one of Alembic."""
    rows = {row for one in CATALOGUES for row in connection.execute(one)}
    return {row for row in rows if row[0] != "alembic_version"}


def test_the_revisions_make_the_tables_of_the_code(
    tables: str, empty_postgres_url: str
) -> None:
    engine = create_engine(with_driver(empty_postgres_url), poolclass=NullPool)
    with engine.begin() as made:
        all_tables.metadata.create_all(made)
    with psycopg.connect(tables) as first, psycopg.connect(empty_postgres_url) as other:
        found = _described(first)
        assert {str(row[0]) for row in found} == set(all_tables.metadata.tables)
        assert found == _described(other)


def test_the_comparison_sees_each_kind_of_difference(tables: str) -> None:
    with psycopg.connect(tables) as connection:
        before = _described(connection)
        for change in (
            "ALTER TABLE threads DROP CONSTRAINT threads_project_or_chat_check",
            "ALTER TABLE runs DROP CONSTRAINT runs_thread_id_fkey",
            "ALTER TABLE runs ALTER opened_at DROP DEFAULT",
            "ALTER TABLE runs ALTER task DROP NOT NULL",
            "ALTER TABLE tasks ALTER kind TYPE varchar",
            "DROP INDEX projects_name_key;"
            " CREATE UNIQUE INDEX projects_name_key ON projects (name)",
        ):
            with connection.transaction(force_rollback=True):
                connection.execute(change)
                assert _described(connection) != before, change
        assert _described(connection) == before


def test_the_metadata_holds_the_tables_of_every_subject() -> None:
    files = {one.stem for one in Path(all_tables.__file__).parent.glob("*.py")}
    assert files - {"__init__", "all_tables", "columns"} == set(all_tables.__all__)


def test_each_time_that_the_database_sets_comes_from_the_clock(tables: str) -> None:
    with psycopg.connect(tables) as connection:
        found = connection.execute(
            "SELECT DISTINCT column_default FROM information_schema.columns"
            " WHERE table_schema = 'public' AND udt_name = 'timestamptz'"
            " AND column_default IS NOT NULL"
        )
        assert found.fetchall() == [("clock_timestamp()",)]


def test_a_second_upgrade_changes_nothing(empty_postgres_url: str) -> None:
    upgrade(empty_postgres_url)
    with psycopg.connect(empty_postgres_url) as connection:
        connection.execute(
            "INSERT INTO settings_for_all"
            " (is_only, writing_rules, answer_language, new_project)"
            " VALUES (true, 'Be short.', 'English', '{}')"
        )
    upgrade(empty_postgres_url)
    with psycopg.connect(empty_postgres_url) as connection:
        kept = connection.execute("SELECT writing_rules FROM settings_for_all")
        assert kept.fetchall() == [("Be short.",)]
