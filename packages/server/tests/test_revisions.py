"""The revisions build the tables that the code describes."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, NullPool, create_engine, inspect, text

from agent_xt_server.data.address import with_driver
from agent_xt_server.data.revisions import upgrade
from agent_xt_server.data.tables import metadata


@pytest.fixture
def engine(empty_postgres_url: str) -> Iterator[Engine]:
    engine = create_engine(with_driver(empty_postgres_url), poolclass=NullPool)
    yield engine
    engine.dispose()


def test_an_empty_database_gets_the_tables(
    engine: Engine, empty_postgres_url: str
) -> None:
    assert inspect(engine).get_table_names() == []
    upgrade(empty_postgres_url)
    tables = set(inspect(engine).get_table_names())
    assert tables == {
        "agents",
        "alembic_version",
        "events",
        "runs",
        "steps",
        "tasks",
    }
    with engine.connect() as connection:
        difference = compare_metadata(MigrationContext.configure(connection), metadata)
    assert difference == []


def test_a_second_upgrade_changes_nothing(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO runs (id, task, state)"
                " VALUES (gen_random_uuid(), 'a task', 'opened')"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM runs")) == 1
        assert connection.scalar(text("SELECT version_num FROM alembic_version"))


def test_the_runs_of_the_first_contract_are_removed(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0001")
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state) VALUES"
                " (gen_random_uuid(), 'a task', 'opened') RETURNING id)"
                " INSERT INTO events (id, run_id, agent_id, seq, time, kind, data)"
                " SELECT id, id, id, 1, now(), 'agent_started', '{}' FROM run"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM events")) == 0
        assert connection.scalar(text("SELECT count(*) FROM runs")) == 0
