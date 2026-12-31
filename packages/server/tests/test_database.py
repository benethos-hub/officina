"""How the server connects to its database."""

from __future__ import annotations

import psycopg
import pytest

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
