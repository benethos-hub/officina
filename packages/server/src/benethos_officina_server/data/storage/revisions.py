"""Bring a database to the newest revision of the tables."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import NullPool, create_engine
from sqlalchemy.exc import OperationalError

from benethos_officina_server.data.storage.address import (
    StorageError,
    options_of,
    with_driver,
)

_MIGRATIONS = Path(__file__).parent / "migrations"
_OF_ANOTHER_VERSION = (
    "The database belongs to another version of the server. Before the alpha no data is"
    " carried over. Make a new database, and the command migrate makes its tables."
)


def upgrade(database_url: str, revision: str = "head") -> None:
    """Run every revision up to one that the database does not have yet."""
    config = _config()
    address = with_driver(database_url)
    engine = create_engine(
        address,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"options": options_of(address)},
    )
    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, revision)
    except OperationalError:
        raise StorageError("The database cannot be reached.") from None
    except CommandError:
        raise StorageError(_OF_ANOTHER_VERSION) from None


def refuse_other_tables(revision: str | None) -> None:
    """Raise ``StorageError`` when a database is not at the newest revision."""
    if revision is None:
        raise StorageError(
            "The database has no tables. The command migrate makes them."
        )
    if revision == newest_revision():
        return
    try:
        ScriptDirectory.from_config(_config()).get_revision(revision)
    except CommandError:
        raise StorageError(_OF_ANOTHER_VERSION) from None
    raise StorageError(
        "The tables of the database are older than this server. The command migrate"
        " brings them up to date."
    )


@cache
def newest_revision() -> str:
    """Return the newest revision that this server knows."""
    found = ScriptDirectory.from_config(_config()).get_current_head()
    if found is None:
        raise RuntimeError("there is no revision")
    return found


def _config() -> Config:
    config = Config()
    # The configuration reads a % as the start of a reference.
    config.set_main_option("script_location", str(_MIGRATIONS).replace("%", "%%"))
    return config
