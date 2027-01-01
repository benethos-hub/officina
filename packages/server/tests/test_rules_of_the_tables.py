"""The database refuses a row that breaks a rule of its table."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from psycopg.errors import ForeignKeyViolation
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Connection,
    DateTime,
    LargeBinary,
    NullPool,
    Table,
    Text,
    Uuid,
    create_engine,
    insert,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError

from benethos_officina_server.data.storage.address import with_driver
from benethos_officina_server.data.storage.tables.all_tables import metadata

# What a column of each type holds when a test says nothing of it.
ANYTHING: dict[type, Any] = {
    BigInteger: 0,
    Boolean: False,
    DateTime: datetime.now(UTC),
    JSONB: {},
    LargeBinary: b"",
    Text: "",
    Uuid: uuid4(),
}
# What a row of each table says that breaks no rule.
HOLDS: dict[str, dict[str, Any]] = {
    "agents": {"state": "ready"},
    "calls": {},
    "files": {"belongs_to": "results"},
    "notices": {"reason": "asks"},
    "person_messages": {},
    "point_changes": {"what": "marked", "by": "agent"},
    "points": {"level": "project", "kind": "fact", "state": "in_use"},
    "project_changes": {"what": "changed"},
    "projects": {
        "results": "auto",
        "questions": "auto",
        "memory": "auto",
        "files_at": "server",
    },
    "repository_packs": {"state": "waiting"},
    "runs": {"state": "opened", "entered_by": "server"},
    "sign_ins": {"kind": "signed_in"},
    "steps": {"sort": "message"},
    "tasks": {"kind": "turn"},
    "threads": {
        "kind": "work",
        "state": "open",
        "opened_by": "server",
        "project_id": uuid4(),
    },
}
# The columns with a fixed list of words.
LISTS = [
    (table.name, column.name)
    for table in metadata.tables.values()
    for column in table.c
    if any(isinstance(one, CheckConstraint) for one in column.constraints)
]
MADE = {"makes_repository": True, "moves_start": True, "repository": "Gates"}
REMOTE = {"remote": "https://git.example/gates"}


@pytest.fixture
def connection(tables: str) -> Iterator[Connection]:
    """A connection whose rows are gone after the test."""
    engine = create_engine(with_driver(tables), poolclass=NullPool)
    with engine.connect() as connection:
        yield connection


def _row(table: Table, **given: Any) -> dict[str, Any]:
    """Return a row that holds a value in each column that needs one."""
    needed = [
        one
        for one in table.c
        if not one.nullable and one.server_default is None and one.identity is None
    ]
    filled = {one.name: ANYTHING[type(one.type)] for one in needed}
    return filled | HOLDS[table.name] | given


def _refused_by(connection: Connection, table: str, **given: Any) -> Any:
    """Return the name of the rule that refuses a row, or ``None``."""
    row = _row(metadata.tables[table], **given)
    try:
        with connection.begin_nested():
            connection.execute(insert(metadata.tables[table]).values(row))
    except IntegrityError as error:
        # A key is looked at last, and the rows of the tests refer to nothing.
        if not isinstance(error.orig, ForeignKeyViolation):
            return error.orig.diag.constraint_name
    return None


@pytest.mark.parametrize("table", HOLDS)
def test_a_row_that_breaks_no_rule_is_stored(
    table: str, connection: Connection
) -> None:
    assert _refused_by(connection, table) is None


@pytest.mark.parametrize(("table", "column"), LISTS)
def test_a_word_that_stands_in_no_list_is_refused(
    table: str, column: str, connection: Connection
) -> None:
    given = {column: "another"}
    assert _refused_by(connection, table, **given) == f"{table}_{column}_check"


@pytest.mark.parametrize(
    ("table", "given", "broken", "rule"),
    [
        ("projects", MADE, {"moves_start": False}, "made_repository"),
        ("projects", MADE, {"repository": None}, "made_repository"),
        ("projects", MADE, REMOTE, "made_repository"),
        ("projects", {"repository": "Gates"} | REMOTE, {"repository": None}, "remote"),
        (
            "projects",
            {"repository": "Gates", "git_server": "gitlab"} | REMOTE,
            {"remote": None},
            "git_server_of_remote",
        ),
    ],
)
def test_a_row_that_breaks_a_rule_is_refused(
    table: str,
    given: dict[str, Any],
    broken: dict[str, Any],
    rule: str,
    connection: Connection,
) -> None:
    assert _refused_by(connection, table, **given) is None
    assert _refused_by(connection, table, **given | broken) == f"{table}_{rule}_check"
