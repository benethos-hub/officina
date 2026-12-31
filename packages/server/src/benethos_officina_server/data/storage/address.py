"""The address of the database, as SQLAlchemy reads it."""

from __future__ import annotations

from sqlalchemy import URL, make_url
from sqlalchemy.exc import ArgumentError


class StorageError(Exception):
    """The database cannot be used. The text never holds its address."""


def with_driver(url: str) -> URL:
    """Return an address of PostgreSQL with the driver of this package."""
    try:
        return make_url(url).set(drivername="postgresql+psycopg")
    except (ArgumentError, ValueError):
        raise StorageError("The address of the database is not valid.") from None


def options_of(url: URL) -> str:
    """Return the options for PostgreSQL: those that an address names, and the zone.

    What is given to the driver beside an address takes the place of what stands in it.
    """
    named = url.query.get("options", ())
    # In another zone the first and the last times do not fit into the type of Python.
    return " ".join(
        (*((named,) if isinstance(named, str) else named), "-c timezone=UTC")
    )
