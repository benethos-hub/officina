"""The address of the database, as SQLAlchemy reads it."""

from __future__ import annotations

from sqlalchemy import URL, make_url


def with_driver(url: str) -> URL:
    """Return an address of PostgreSQL with the driver of this package."""
    return make_url(url).set(drivername="postgresql+psycopg")
