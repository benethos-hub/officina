"""The names of the columns follow one pattern."""

from __future__ import annotations

import re
from typing import Any, Final

from sqlalchemy import CheckConstraint, Column, DateTime, Uuid
from sqlalchemy.dialects import postgresql

from benethos_officina_server.data.storage.tables.all_tables import metadata

# The table that a column refers to, where its name has another word for it.
ROLES: Final = {
    "parent_id": "agents",
    "child_id": "agents",
    "workplace_owner_id": "agents",
    "workplace_origin_id": "agents",
    "type_id": "catalog_entries",
    "workflow_id": "catalog_entries",
    "check_id": "catalog_entries",
    "chat_id": "threads",
    "pack_id": "repository_packs",
    "removal_id": "file_removals",
}
TABLES: Final = list(metadata.tables.values())
COLUMNS: Final = [column for table in TABLES for column in table.c]


def _names(column: Column[Any], other: Column[Any]) -> bool:
    """Say whether the name of a column says what it refers to."""
    if other.name != "id":
        # It is one half of a key. The other half refers to the id.
        return column.name == other.name
    if column.name in ROLES:
        return ROLES[column.name] == other.table.name
    one = other.table.name.removesuffix("s")
    return column.name == f"{one}_id" or column.name.endswith(f"_{one}_id")


def test_a_column_says_what_it_refers_to() -> None:
    pairs = [(one, key.column) for one in COLUMNS for key in one.foreign_keys]
    assert [str(one) for one, other in pairs if not _names(one, other)] == []
    assert set(ROLES) <= {one.name for one, _ in pairs}


def test_an_id_says_that_it_is_one() -> None:
    ids = [one for one in COLUMNS if isinstance(one.type, Uuid) and one.name != "id"]
    assert [str(one) for one in ids if not one.name.endswith("_id")] == []


def test_who_did_something_is_called_a_user() -> None:
    assert [str(one) for one in COLUMNS if one.name.endswith("by_id")] == []


def test_a_time_ends_with_at_and_nothing_else_does() -> None:
    times = {str(one) for one in COLUMNS if isinstance(one.type, DateTime)}
    assert {str(one) for one in COLUMNS if one.name.endswith("_at")} == times


def test_what_the_database_counts_is_an_id_or_a_position() -> None:
    counted = {one.name for one in COLUMNS if one.identity is not None}
    assert counted == {"id", "position"}


def test_a_word_from_a_fixed_list_is_checked() -> None:
    listed = re.compile(r"(.+_)?(by|kind|mode|role|state|what)")
    free = {
        str(one)
        for one in COLUMNS
        if listed.fullmatch(one.name)
        and not any(isinstance(rule, CheckConstraint) for rule in one.constraints)
    }
    # The contract of the events holds the list of their kinds.
    assert free == {"events.kind"}


def test_no_name_needs_quotes() -> None:
    quoted = postgresql.dialect().identifier_preparer.quote
    names = [str(one) for one in [*TABLES, *COLUMNS] if quoted(one.name) != one.name]
    assert names == []
