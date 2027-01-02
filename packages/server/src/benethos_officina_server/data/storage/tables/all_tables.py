"""Every table of the database.

A module enters its tables in the metadata when it is imported. Whoever needs all of
them takes the metadata from here.
"""

from __future__ import annotations

from benethos_officina_server.data.storage.tables import (
    files,
    members,
    memory,
    projects,
    results,
    threads,
    users,
)
from benethos_officina_server.data.storage.tables.metadata import metadata

__all__ = [
    "files",
    "members",
    "memory",
    "metadata",
    "projects",
    "results",
    "threads",
    "users",
]
