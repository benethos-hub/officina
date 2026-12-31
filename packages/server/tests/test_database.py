"""How the server connects to its database."""

from __future__ import annotations

import psycopg
import pytest
from sqlalchemy import text

from benethos_officina_server.data.storage.address import options_of, with_driver
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.revisions import upgrade

ADDRESS = "postgresql://db.example/x"


@pytest.mark.parametrize(
    ("query", "options"),
    [
        ("", "-c timezone=UTC"),
        ("?options=-csearch_path%3Done", "-csearch_path=one -c timezone=UTC"),
        ("?options=-ca%3D1&options=-cb%3D2", "-ca=1 -cb=2 -c timezone=UTC"),
    ],
    ids=["none", "one", "two"],
)
def test_the_options_of_the_address_stay(query: str, options: str) -> None:
    assert options_of(with_driver(ADDRESS + query)) == options


async def test_the_server_reads_the_schema_that_the_address_names(
    empty_postgres_url: str,
) -> None:
    with psycopg.connect(empty_postgres_url) as connection:
        connection.execute("CREATE SCHEMA own")
    url = f"{empty_postgres_url}?options=-csearch_path%3Down"
    upgrade(url)
    database = Database(url)
    try:
        await database.look_at_tables()
    finally:
        await database.close()


async def _shown(database: Database, *names: str) -> list[str]:
    async with database.transaction() as data:
        connection = data.runs._connection
        return [str(await connection.scalar(text(f"SHOW {name}"))) for name in names]


async def test_the_server_works_on_after_its_connections_ended(
    database: Database, tables: str
) -> None:
    await database.revision()
    with psycopg.connect(tables) as connection:
        ended = connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()"
        ).fetchall()
    assert ended
    assert await database.revision() is not None


async def test_a_transaction_that_stays_open_has_a_limit(
    database: Database, tables: str
) -> None:
    limit = "idle_in_transaction_session_timeout"
    assert await _shown(database, limit, "timezone") == ["1min", "UTC"]
    # A person can name another one in the address.
    url = f"{tables}?options=-c%20{limit}%3D5000&connect_timeout=3"
    other = Database(url)
    try:
        assert await _shown(other, limit, "timezone") == ["5s", "UTC"]
    finally:
        await other.close()
