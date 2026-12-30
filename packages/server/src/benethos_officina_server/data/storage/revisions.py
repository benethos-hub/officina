"""Bring a database to the newest revision of the tables."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import NullPool, create_engine
from sqlalchemy.exc import OperationalError

from benethos_officina_server.data.storage.address import StorageError, with_driver

_MIGRATIONS = Path(__file__).parent / "migrations"


def upgrade(database_url: str, revision: str = "head") -> None:
    """Run every revision up to one that the database does not have yet."""
    config = _config()
    engine = create_engine(
        with_driver(database_url), poolclass=NullPool, hide_parameters=True
    )
    try:
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, revision)
    except OperationalError:
        raise StorageError("The database cannot be reached.") from None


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
