"""The database refuses a row that breaks a rule of its table."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import ForeignKeyViolation, NotNullViolation
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Connection,
    DateTime,
    LargeBinary,
    NullPool,
    Table,
    Text,
    Uuid,
    create_engine,
    delete,
    insert,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.exc import IntegrityError

from benethos_officina_server.data.storage.address import with_driver
from benethos_officina_server.data.storage.tables.all_tables import metadata

SOME_ID, NOW = uuid4(), datetime.now(UTC)
# What a column of each type holds when a test says nothing of it.
ANYTHING: dict[type, Any] = {
    ARRAY: [],
    BigInteger: 0,
    Boolean: False,
    DateTime: NOW,
    JSONB: {},
    LargeBinary: b"",
    Text: "",
    Uuid: SOME_ID,
}
# What a row of each table says that breaks no rule.
HOLDS: dict[str, dict[str, Any]] = {
    "agents": {"state": "ready"},
    "calls": {"question": "Which file?"},
    "catalog_entries": {"kind": "agent_type"},
    "chat_members": {"access": "read"},
    "memory_directories": {},
    "file_removals": {"removed_by": "coordinator"},
    "files": {"belongs_to": "results", "project_id": SOME_ID, "run_id": SOME_ID},
    "notices": {"reason": "asks"},
    "person_messages": {},
    "point_changes": {"what": "marked", "by": "agent"},
    "points": {"level": "project", "kind": "fact", "state": "in_use"},
    "project_changes": {"what": "changed"},
    "project_members": {"access": "read"},
    "projects": {
        "results": "auto",
        "questions": "auto",
        "memory": "auto",
    },
    "repository_packs": {"state": "waiting"},
    "runs": {"state": "opened", "entered_by": "server"},
    "settings_for_all": {"is_only": True},
    "sign_ins": {"kind": "signed_in"},
    "steps": {"sort": "message"},
    "tasks": {"kind": "turn"},
    "thread_results": {"state": "waiting"},
    "threads": {
        "kind": "work",
        "state": "open",
        "opened_by": "server",
        "project_id": SOME_ID,
    },
    "users": {"role": "user", "password_set_at": NOW},
}
# What another rule asks for when a column with a list holds a word.
TOGETHER: dict[tuple[str, str], dict[str, Any]] = {
    ("agents", "pause_reason"): {"paused_at": NOW},
    ("calls", "outcome"): {"result": ""},
    ("points", "outcome"): {"kind": "finding"},
    ("repository_packs", "wanted_kind"): {"wanted_name": "v1"},
    ("threads", "held_for"): {"held_by": SOME_ID},
}
# The columns with a fixed list of words.
LISTS = [
    column
    for table in metadata.tables.values()
    for column in table.c
    if any(isinstance(one, CheckConstraint) for one in column.constraints)
]
MADE = {"makes_repository": True, "repository": "Gates"}
REMOTE = {"remote": "https://git.example/gates", "repository": "Gates"}
BY_PERSON = {"opened_by": "person", "opened_by_id": SOME_ID}
CHAT = {"kind": "chat", "project_id": None} | BY_PERSON
HANDED_OVER = {"what": "handed_over", "about_user_id": SOME_ID}
SHARED = {"what": "shared", "about_user_id": SOME_ID}
REMOVED = {"removal": SOME_ID}
REMOVED_BY_PERSON = {"removed_by": "person", "removed_by_user_id": SOME_ID}
IN_CHAT = {"project_id": None, "chat_id": SOME_ID, "version": 1}
WAITS = {"project_id": None, "run_id": None, "by_id": SOME_ID}
OF_AGENT = {"level": "agent", "agent_id": SOME_ID, "thread_id": SOME_ID}
NOTE = {"kind": "note", "level": "thread", "thread_id": SOME_ID}
REQUEST = {"request_number": 7, "request_address": "https://git.example/gates/pulls/7"}
WRITTEN = {
    "text": "",
    "subjects": [],
    "reaches_to": 1,
    "run_id": SOME_ID,
    "written_at": NOW,
}
PAUSED = {
    "state": "paused",
    "pause_reason": "provider_away",
    "paused_at": NOW,
    "goes_on_at": NOW,
}
WITHOUT_MONEY = {"state": "paused", "pause_reason": "money", "paused_at": NOW}
WISH = {
    "wish_id": SOME_ID,
    "wish_asked_at": NOW,
    "wish_begun": False,
    "wish_by_user_id": SOME_ID,
}
WORKPLACE = {
    "workplace_owner_id": SOME_ID,
    "workplace_has_copy": True,
    "workplace_keeps_work": True,
}
# For each rule a row that keeps it, and what breaks it there.
RULES: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = [
    ("agents", "pause", PAUSED, {"state": "ready"}),
    ("agents", "pause", PAUSED, {"goes_on_at": None}),
    ("agents", "pause", PAUSED, {"paused_at": None}),
    # It goes on, and nobody knows yet whether its provider is back.
    (
        "agents",
        "pause",
        {"pause_reason": "provider_away", "paused_at": NOW},
        {"state": "paused"},
    ),
    ("agents", "pause", PAUSED, {"pause_reason": None}),
    ("agents", "pause", PAUSED, {"pause_reason": None, "paused_at": None}),
    # It waits for a person, so there is no time at which it goes on.
    ("agents", "pause", WITHOUT_MONEY, {"goes_on_at": NOW}),
    ("agents", "wish", WISH, {"wish_by_user_id": None}),
    ("agents", "wish", WISH, {"wish_begun": None}),
    ("agents", "wish", {}, {"wish_keep": "The prices."}),
    ("agents", "work", {"branch": "a", "commit": "b"}, {"commit": None}),
    ("agents", "workplace", WORKPLACE, {"workplace_has_copy": None}),
    ("agents", "workplace", WORKPLACE, {"workplace_owner_id": None}),
    ("agents", "workplace", {}, {"workplace_origin_id": SOME_ID}),
    ("agents", "workplace", {}, {"workplace_start_commit": "b"}),
    ("calls", "ended", {"outcome": "answered", "result": ""}, {"result": None}),
    ("calls", "one_thing", {}, {"question": None}),
    ("calls", "one_thing", {}, {"command": "make"}),
    ("calls", "one_thing", {}, {"child_id": SOME_ID}),
    ("memory_directories", "written", WRITTEN, {"run_id": None}),
    ("files", "author", {}, {"by_id": SOME_ID}),
    ("files", "author", {}, {"run_id": None}),
    ("files", "place", {}, {"chat_id": SOME_ID}),
    ("files", "place", IN_CHAT, {"version": None}),
    ("files", "place", IN_CHAT, REMOVED),
    ("files", "place", WAITS, {"version": 1}),
    ("notices", "run", {"wakes": True, "run_id": SOME_ID}, {"run_id": None}),
    ("file_removals", "user", REMOVED_BY_PERSON, {"removed_by": "coordinator"}),
    ("file_removals", "user", {}, {"removed_by": "person"}),
    ("point_changes", "user", {"by": "person", "by_id": SOME_ID}, {"by": "agent"}),
    ("points", "finding", {"kind": "finding", "outcome": "open"}, {"outcome": None}),
    ("points", "note", NOTE, OF_AGENT),
    ("points", "pin", {"pinned": True}, {"state": "offered"}),
    ("points", "place", OF_AGENT, {"thread_id": None}),
    ("points", "place", OF_AGENT, {"level": "thread"}),
    ("points", "place", {}, {"thread_id": SOME_ID}),
    ("project_changes", "about_user", HANDED_OVER, {"about_user_id": None}),
    ("project_changes", "about_user", HANDED_OVER, {"what": "changed"}),
    ("project_changes", "about_user", SHARED, {"about_user_id": None}),
    ("projects", "git_server_of_remote", {}, {"git_server": "gitlab"}),
    ("projects", "made_repository", MADE, {"repository": None}),
    ("projects", "made_repository", MADE, REMOTE),
    ("projects", "remote", REMOTE, {"repository": None}),
    (
        "repository_packs",
        "failed",
        {"state": "failed", "reason": "It was lost."},
        {"reason": None},
    ),
    ("repository_packs", "named_states", {}, {"states": {}}),
    (
        "repository_packs",
        "wanted_state",
        {"wanted_kind": "tag", "wanted_name": "v1"},
        {"wanted_name": None},
    ),
    ("runs", "keep", {"folds_to": 1, "keep": "The names."}, {"folds_to": None}),
    ("runs", "user", {}, {"entered_by": "person"}),
    ("runs", "work", {"branch": "a", "commit": "b"}, {"branch": None}),
    ("settings_for_all", "only", {}, {"is_only": False}),
    ("thread_results", "request", REQUEST, {"request_address": None}),
    ("threads", "chat", CHAT, {"opened_by": "server", "opened_by_id": None}),
    ("threads", "held", {"held_by": SOME_ID, "held_for": "notices"}, {"held_by": None}),
    (
        "threads",
        "checked",
        {"checked_at": NOW, "checked_in": SOME_ID},
        {"checked_in": None},
    ),
    (
        "threads",
        "moved",
        {"moved_at": NOW, "moved_after_place": 1},
        {"moved_at": None},
    ),
    ("threads", "project_or_chat", CHAT, {"project_id": SOME_ID}),
    ("threads", "project_or_chat", {}, {"project_id": None}),
    ("threads", "user", BY_PERSON, {"opened_by": "coordinator"}),
    ("users", "password", {}, {"one_time_until": NOW}),
]


@pytest.fixture(scope="module")
def empty_tables(tables: str) -> str:
    """The address of the shared database, without what other tests left in it."""
    with psycopg.connect(tables) as connection:
        connection.execute(f"TRUNCATE {', '.join(metadata.tables)}")
    return tables


@pytest.fixture
def connection(empty_tables: str) -> Iterator[Connection]:
    """A connection whose rows are gone after the test."""
    engine = create_engine(with_driver(empty_tables), poolclass=NullPool)
    with engine.connect() as connection:
        yield connection


def _row(table: Table, **given: Any) -> dict[str, Any]:
    """Return a row that holds a value in each column that needs one."""
    needed = [
        one
        for one in table.c
        if not one.nullable and one.server_default is None and one.identity is None
    ]
    filled = {one.key: ANYTHING[type(one.type)] for one in needed}
    return filled | HOLDS.get(table.name, {}) | given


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


@pytest.mark.parametrize("column", LISTS, ids=str)
def test_a_word_that_stands_in_no_list_is_refused(
    column: Column[str], connection: Connection
) -> None:
    table = column.table.name
    given = TOGETHER.get((table, column.key), {}) | {column.key: "another"}
    assert _refused_by(connection, table, **given) == f"{table}_{column.name}_check"


@pytest.mark.parametrize(("table", "rule", "given", "broken"), RULES)
def test_a_row_that_breaks_a_rule_is_refused(
    table: str,
    rule: str,
    given: dict[str, Any],
    broken: dict[str, Any],
    connection: Connection,
) -> None:
    assert _refused_by(connection, table, **given) is None
    assert _refused_by(connection, table, **given | broken) == f"{table}_{rule}_check"


def test_every_rule_is_tested() -> None:
    of_tables = {
        one.name
        for table in metadata.tables.values()
        for one in table.constraints
        if isinstance(one, CheckConstraint)
    }
    assert {f"{table}_{rule}_check" for table, rule, *_ in RULES} == of_tables


@pytest.mark.parametrize(
    ("table", "missing"),
    [("points", "project_id"), ("runs", "thread_id"), ("runs", "place")],
)
def test_a_row_without_what_it_belongs_to_is_refused(
    table: str, missing: str, connection: Connection
) -> None:
    row = _row(metadata.tables[table], **{missing: None})
    with pytest.raises(IntegrityError) as refused:
        connection.execute(insert(metadata.tables[table]).values(row))
    assert isinstance(refused.value.orig, NotNullViolation)
    assert refused.value.orig.diag.column_name == missing


def test_what_a_user_signs_in_with_goes_with_the_user(connection: Connection) -> None:
    users = metadata.tables["users"]
    connection.execute(insert(users).values(_row(users)))
    names = ("sessions", "tokens", "code_apps", "passkey_devices", "recovery_codes")
    of_user = [metadata.tables[name] for name in names]
    for table in of_user:
        connection.execute(insert(table).values(_row(table)))
    # Rows of other tests can be there too.
    connection.execute(delete(users).where(users.c.id == SOME_ID))
    left = [select(one).where(one.c.user_id == SOME_ID) for one in of_user]
    assert [connection.execute(one).all() for one in left] == [[]] * 5
