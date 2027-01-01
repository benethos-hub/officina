"""The revisions build the tables that the code describes."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, NullPool, create_engine, inspect, text

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.events import (
    AgentWaitsData,
)
from benethos_officina_server.data.storage import revisions
from benethos_officina_server.data.storage.address import with_driver
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.data.storage.tables import all_tables


@pytest.fixture
def engine(empty_postgres_url: str) -> Iterator[Engine]:
    engine = create_engine(with_driver(empty_postgres_url), poolclass=NullPool)
    yield engine
    engine.dispose()


def _downgrade(engine: Engine, revision: str) -> None:
    """Go back to a revision. The server itself never does so."""
    config = Config()
    folder = Path(revisions.__file__).parent / "migrations"
    config.set_main_option("script_location", str(folder).replace("%", "%%"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, revision)


def test_an_empty_database_gets_the_tables(
    engine: Engine, empty_postgres_url: str
) -> None:
    assert inspect(engine).get_table_names() == []
    upgrade(empty_postgres_url)
    tables = set(inspect(engine).get_table_names())
    assert tables == {
        "agents",
        "alembic_version",
        "answered_requests",
        "apps",
        "calls",
        "credentials",
        "devices",
        "events",
        "file_parts",
        "repository_packs",
        "directories",
        "repository_pack_parts",
        "files",
        "files_of_texts",
        "notices",
        "person_messages",
        "point_changes",
        "points",
        "project_changes",
        "projects",
        "recovery_codes",
        "runs",
        "sessions",
        "sign_ins",
        "settings_for_all",
        "steps",
        "tasks",
        "threads",
        "tokens",
        "users",
    }
    with engine.connect() as connection:
        difference = compare_metadata(
            MigrationContext.configure(connection), all_tables.metadata
        )
    assert difference == []


def test_the_metadata_holds_the_tables_of_every_subject() -> None:
    files = {one.stem for one in Path(all_tables.__file__).parent.glob("*.py")}
    assert files - {"__init__", "all_tables"} == set(all_tables.__all__)


def test_a_second_upgrade_changes_nothing(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO runs (id, task, state, entered_by)"
                " VALUES (gen_random_uuid(), 'a task', 'opened', 'person')"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM runs")) == 1
        assert connection.scalar(text("SELECT version_num FROM alembic_version"))


def test_the_runs_of_the_first_contract_are_removed(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0001")
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state) VALUES"
                " (gen_random_uuid(), 'a task', 'opened') RETURNING id)"
                " INSERT INTO events (id, run_id, agent_id, seq, time, kind, data)"
                " SELECT id, id, id, 1, now(), 'agent_started', '{}' FROM run"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM events")) == 0
        assert connection.scalar(text("SELECT count(*) FROM runs")) == 0


def test_an_agent_from_before_gets_a_whole_type(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0003")
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state) VALUES"
                " (gen_random_uuid(), 'a task', 'opened') RETURNING id)"
                " INSERT INTO agents (id, run_id, type, model, task, state, turn,"
                " turn_open, lost_turns, input_tokens, output_tokens)"
                " SELECT id, id, 'reader', 'small', 'a task', 'ready', 0, false, 0,"
                " 0, 0 FROM run"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        stored = connection.scalar(text("SELECT type FROM agents"))
    # It was stored before a type said how far its agents read in the memory.
    kind = AgentType.model_validate_json(json.dumps(stored | {"memory": "none"}))
    assert (kind.name, kind.model, kind.tools) == ("reader", "small", ("read_file",))


def test_a_stored_type_loses_a_field_that_is_gone(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0007")
    kind = {
        "name": "reader",
        "description": "Reads.",
        "model": "small",
        "tools": [],
        "spawns": [],
        "adviser": None,
        "instructions": "Read.",
    }
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state) VALUES"
                " (gen_random_uuid(), 'a task', 'opened') RETURNING id)"
                " INSERT INTO agents (id, run_id, type, task, state, turn,"
                " turn_open, lost_turns, input_tokens, output_tokens)"
                " SELECT id, id, CAST(:kind AS jsonb), 'a task', 'ready', 0, false,"
                " 0, 0, 0 FROM run"
            ),
            {"kind": json.dumps(kind)},
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        stored = connection.scalar(text("SELECT type FROM agents"))
    assert stored == {name: kind[name] for name in kind if name != "adviser"}


def test_an_agent_from_before_keeps_where_it_works(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0029")
    kind = {"name": "one", "description": "Works.", "model": "small", "tools": []}
    kind |= {"spawns": [], "instructions": "Work."}
    with engine.begin() as connection:
        for place in ("own", "none"):
            connection.execute(
                text(
                    "WITH run AS (INSERT INTO runs (id, task, state, entered_by)"
                    " VALUES (gen_random_uuid(), 'a task', 'opened', 'person')"
                    " RETURNING id)"
                    " INSERT INTO agents (id, run_id, copy_owner, type, task, state,"
                    " turn, turn_open, lost_turns, input_tokens, output_tokens)"
                    " SELECT id, id, CASE WHEN :owns THEN id END,"
                    " CAST(:kind AS jsonb), 'a task', 'ready', 0, false, 0, 0, 0"
                    " FROM run"
                ),
                {
                    "owns": place == "own",
                    "kind": json.dumps(kind | {"working_copy": place}),
                },
            )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT type, has_copy FROM agents")).all()
    found = {stored["workplace"]: has_copy for stored, has_copy in rows}
    assert found == {"own": True, "none": False}


@pytest.mark.parametrize(
    ("turn", "turn_open", "lost_turns", "reason"),
    [
        (0, False, 0, None),
        (1, True, 0, None),
        (1, False, 0, "results"),
        (2, True, 0, "results"),
        (2, True, 1, "worker_lost"),
    ],
)
def test_an_agent_from_before_keeps_why_it_goes_on(
    turn: int,
    turn_open: bool,
    lost_turns: int,
    reason: str | None,
    engine: Engine,
    empty_postgres_url: str,
) -> None:
    upgrade(empty_postgres_url, "0008")
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state) VALUES"
                " (gen_random_uuid(), 'a task', 'running') RETURNING id)"
                " INSERT INTO agents (id, run_id, type, task, state, turn,"
                " turn_open, lost_turns, input_tokens, output_tokens)"
                " SELECT id, id, '{}', 'a task', 'ready', :turn, :turn_open,"
                " :lost_turns, 0, 0 FROM run"
            ),
            {"turn": turn, "turn_open": turn_open, "lost_turns": lost_turns},
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT went_on FROM agents")) == reason


def test_a_waiting_call_from_before_waits_for_a_result(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0009")
    data = {"calls": [{"call_id": one, "tool": "ask_above"} for one in ("b", "a")]}
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state) VALUES"
                " (gen_random_uuid(), 'a task', 'running') RETURNING id),"
                " agent AS (INSERT INTO agents (id, run_id, type, task, state, turn,"
                " turn_open, lost_turns, input_tokens, output_tokens)"
                " SELECT id, id, '{}', 'a task', 'waiting', 1, false, 0, 0, 0 FROM run"
                " RETURNING id)"
                " INSERT INTO events (id, run_id, agent_id, turn, seq, time, kind,"
                " data)"
                " SELECT id, id, id, 1, 1, now(), 'agent_waits', CAST(:data AS jsonb)"
                " FROM agent"
            ),
            {"data": json.dumps(data)},
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        stored = connection.scalar(text("SELECT data FROM events"))
    calls = AgentWaitsData.model_validate_json(json.dumps(stored)).calls
    assert [(one.call_id, one.waits_for) for one in calls] == [
        ("b", "result"),
        ("a", "result"),
    ]


def test_a_line_from_before_names_the_run_that_holds_it(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0019")
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH project AS (INSERT INTO projects (id, name, description,"
                " instructions, lasting_branches) VALUES (gen_random_uuid(), 'cars',"
                " '', '', false) RETURNING id), thread AS (INSERT INTO threads (id,"
                " project_id, title, short, state, held) SELECT gen_random_uuid(), id,"
                " held::text, held::text, 'open', held FROM project,"
                " unnest(ARRAY[true, false]) AS held RETURNING id)"
                " INSERT INTO runs (id, task, state, thread_id, place)"
                " SELECT gen_random_uuid(), state, state, id, place FROM thread,"
                " unnest(ARRAY['stopped', 'failed', 'waiting'])"
                " WITH ORDINALITY AS runs (state, place)"
            )
        )
    upgrade(empty_postgres_url, "0021")
    with engine.connect() as connection:
        held = connection.execute(
            text(
                "SELECT threads.title, runs.state, held_for FROM threads"
                " LEFT JOIN runs ON runs.id = threads.held_by ORDER BY title"
            )
        ).all()
    assert [tuple(one) for one in held] == [
        ("false", None, None),
        ("true", "failed", "failure"),
    ]


def test_an_event_from_an_earlier_contract_is_still_valid(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0014")
    text_of = {"text": "a task", "cut": False}
    started = {"agent": "reader", "model": "small", "task": text_of}
    stored = {"branch": "work", "commit": "0a" * 20, "origin": None}
    said = {"text": {"text": "", "cut": False}, "tools": [], "tools_cut": False}
    said |= {"input_tokens": 5, "output_tokens": 2}
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state) VALUES"
                " (gen_random_uuid(), 'a task', 'running') RETURNING id),"
                " agent AS (INSERT INTO agents (id, run_id, type, task, state, turn,"
                " turn_open, lost_turns, input_tokens, output_tokens)"
                " SELECT id, id, '{}', 'a task', 'working', 1, true, 0, 0, 0 FROM run"
                " RETURNING id)"
                " INSERT INTO events (id, run_id, agent_id, turn, seq, time, kind,"
                " data)"
                " SELECT gen_random_uuid(), id, id, 1, new.seq, now(), new.kind,"
                " new.data FROM agent, (VALUES"
                " (1, 'agent_started', CAST(:started AS jsonb)),"
                " (2, 'branch_stored', CAST(:stored AS jsonb)),"
                " (3, 'model_responded', CAST(:said AS jsonb)))"
                " AS new (seq, kind, data)"
            ),
            {
                "started": json.dumps(started),
                "stored": json.dumps(stored),
                "said": json.dumps(said),
            },
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        rows = connection.scalars(text("SELECT data FROM events ORDER BY seq"))
        first, second, third = rows
    assert first["record"] is None
    assert second["thread"] is None
    assert third["thinking_tokens"] is None


def test_a_project_from_before_consoles_gets_the_settings(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0020")
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH project AS (INSERT INTO projects (id, name, description,"
                " instructions, lasting_branches) VALUES (gen_random_uuid(), 'cars',"
                " '', '', false) RETURNING id)"
                " INSERT INTO threads (id, project_id, title, short, state)"
                " SELECT gen_random_uuid(), id, 'One', 'one', 'open' FROM project"
            )
        )
    upgrade(empty_postgres_url, "0021")
    with engine.connect() as connection:
        project = connection.execute(
            text(
                "SELECT coordinator, coordinator_model, notices, threads_at_work,"
                " papers, results, questions FROM projects"
            )
        ).one()
        thread = connection.execute(
            text("SELECT kind, opened_by, held_for, notice_runs FROM threads")
        ).one()
    assert tuple(project) == (None, None, True, 3, [], "auto", "auto")
    assert tuple(thread) == ("work", "person", None, 0)


def test_a_project_from_before_gets_a_console(
    engine: Engine, empty_postgres_url: str
) -> None:
    """One of the projects has threads with the names that a console would get."""
    upgrade(empty_postgres_url, "0021")
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH project AS (INSERT INTO projects (id, name, description,"
                " instructions, lasting_branches, notices, threads_at_work, papers,"
                " results, questions) SELECT gen_random_uuid(), name, '', '', false,"
                " true, 3, '[]', 'auto', 'auto' FROM unnest(ARRAY['cars', 'yard'])"
                " AS name RETURNING id, name)"
                " INSERT INTO threads (id, project_id, title, short, state, kind,"
                " opened_by, notice_runs) SELECT gen_random_uuid(), id, short, short,"
                " 'open', 'work', 'person', 0 FROM project,"
                " unnest(ARRAY['console', 'console-2', 'works']) AS short"
                " WHERE name = 'cars'"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        consoles = connection.execute(
            text(
                "SELECT projects.name, title, short, opened_by, state FROM threads"
                " JOIN projects ON projects.id = project_id WHERE kind = 'console'"
                " ORDER BY projects.name"
            )
        ).all()
    assert [tuple(one) for one in consoles] == [
        ("cars", "Console", "console-3", "server", "open"),
        ("yard", "Console", "console", "server", "open"),
    ]


def test_a_project_from_before_gets_limits_for_its_memory_and_every_skill(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0038")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO projects (id, name, description, instructions,"
                " makes_repository, lasting_branches, moves_start, notices,"
                " threads_at_work, papers, results, questions, files_at, folders,"
                " links) VALUES (gen_random_uuid(), 'cars', '', '', false, false,"
                " false, true, 3, '[]', 'auto', 'auto', 'server', '[]', '[]')"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        project = connection.execute(
            text(
                "SELECT memory, pinned_size, thread_points_size, archive_size, skills"
                " FROM projects"
            )
        ).one()
    assert tuple(project) == ("auto", 4_000, 2_000, 10_000_000, "all")


def test_what_is_there_already_gets_no_line_and_a_directory(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0050")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO projects (id, name, description, instructions,"
                " makes_repository, lasting_branches, moves_start, notices,"
                " threads_at_work, papers, results, questions, files_at, folders,"
                " links, memory, pinned_size, thread_points_size, archive_size,"
                " skills) VALUES (gen_random_uuid(), 'cars', '', '', false, false,"
                " false, true, 3, '[]', 'auto', 'auto', 'server', '[]', '[]',"
                " 'auto', 4000, 2000, 1000, '\"all\"')"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        found = connection.scalars(text("SELECT directory_size FROM projects")).all()
    assert found == [2_000]
    _downgrade(engine, "0050")
    upgrade(empty_postgres_url)


def test_the_notes_from_before_become_points_and_go_back(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0043")
    long = "a" * 8_000
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO projects (id, name, description, instructions,"
                " makes_repository, lasting_branches, moves_start, notices,"
                " threads_at_work, papers, results, questions, files_at, folders,"
                " links, memory, pinned_size, thread_points_size, archive_size,"
                " skills) VALUES (gen_random_uuid(), 'cars', '', '', false, false,"
                " false, true, 3, '[]', 'auto', 'auto', 'server', '[]', '[]',"
                " 'auto', 4000, 2000, 1000, '\"all\"')"
            )
        )
        connection.execute(
            text(
                "WITH console AS (INSERT INTO threads (id, project_id, title, short,"
                " state, kind, opened_by, notice_runs) SELECT gen_random_uuid(), id,"
                " 'Console', 'console', 'open', 'console', 'server', 0 FROM projects"
                " RETURNING id) INSERT INTO notes (thread_id, name, text, written_by,"
                " written_at) SELECT id, name, words, writer, CAST(day AS timestamptz)"
                " FROM console, (VALUES"
                " ('plan', :long, 'person', '2026-12-29T10:00:00Z'),"
                " ('goals', 'Know the cars.', 'coordinator', '2026-12-28T10:00:00Z'))"
                " AS old (name, words, writer, day)"
            ),
            {"long": long},
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT points.text, points.state, level, points.kind, what, by,"
                " before, created_at = time AS same,"
                " threads.project_id = points.project_id AS fits,"
                " extract(day FROM time AT TIME ZONE 'UTC') AS day"
                " FROM points JOIN point_changes ON point_id = points.id"
                " JOIN threads ON threads.id = thread_id ORDER BY points.id"
            )
        ).all()
    assert [tuple(one) for one in rows] == [
        (
            words,
            "in_use",
            "thread",
            "note",
            "written",
            by,
            {"state": "taken_back"},
            True,
            True,
            day,
        )
        for words, by, day in (
            ("goals\nKnow the cars.", "coordinator", 28),
            (f"plan\n{long}", "person", 29),
        )
    ]
    _downgrade(engine, "0043")
    with engine.connect() as connection:
        back = connection.execute(
            text("SELECT name, text, written_by FROM notes ORDER BY written_at")
        ).all()
        left = connection.scalar(text("SELECT count(*) FROM points"))
    assert [(one.text, one.written_by) for one in back] == [
        ("goals\nKnow the cars.", "coordinator"),
        (f"plan\n{long}", "person"),
    ]
    assert all(one.name.startswith("note-") for one in back)
    assert left == 0


def test_a_stored_type_loses_the_tools_for_the_old_notes(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0043")
    tools = ["read_run", "list_notes", "write_note", "read_note", "remove_note"]
    with engine.begin() as connection:
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state, entered_by) VALUES"
                " (gen_random_uuid(), 'a task', 'opened', 'person') RETURNING id)"
                " INSERT INTO agents (id, run_id, type, task, state, turn, turn_open,"
                " lost_turns, input_tokens, output_tokens, has_copy, copy_counts)"
                " SELECT id, id, CAST(:kind AS jsonb), 'a task', 'ready', 0, false, 0,"
                " 0, 0, false, false FROM run"
            ),
            {"kind": json.dumps({"name": "coordinator", "tools": tools})},
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        stored = connection.scalar(text("SELECT type FROM agents"))
    assert stored == {"name": "coordinator", "tools": ["read_run", "write_note"]}


def test_a_file_from_before_gets_its_side(
    engine: Engine, empty_postgres_url: str
) -> None:
    """The first version of a name decided, whoever saved the later ones."""
    upgrade(empty_postgres_url, "0046")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO projects (id, name, description, instructions,"
                " makes_repository, lasting_branches, moves_start, notices,"
                " threads_at_work, papers, results, questions, files_at, folders,"
                " links, memory, pinned_size, thread_points_size, archive_size,"
                " skills) VALUES (gen_random_uuid(), 'cars', '', '', false, false,"
                " false, true, 3, '[]', 'auto', 'auto', 'server', '[]', '[]',"
                " 'auto', 4000, 2000, 1000, '\"all\"')"
            )
        )
        # Of a file without a version some parts are missing.
        connection.execute(
            text(
                "WITH run AS (INSERT INTO runs (id, task, state, entered_by) VALUES"
                " (gen_random_uuid(), 'a task', 'opened', 'person') RETURNING id)"
                " INSERT INTO files (id, project_id, name, size, version, run_id)"
                " SELECT gen_random_uuid(), projects.id, old.name, 1, old.version,"
                " CASE WHEN by_agent THEN run.id END FROM projects, run, (VALUES"
                " ('fees.csv', 1, false), ('fees.csv', 2, true),"
                " ('fees.csv', NULL, true), ('new.csv', NULL, false),"
                " ('new.md', NULL, true), ('report.md', 1, true),"
                " ('report.md', 2, false), ('report.md', NULL, false))"
                " AS old (name, version, by_agent)"
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        sides = connection.execute(
            text("SELECT DISTINCT name, belongs_to FROM files ORDER BY name")
        ).all()
    assert [tuple(one) for one in sides] == [
        ("fees.csv", "attachments"),
        ("new.csv", "attachments"),
        ("new.md", "results"),
        ("report.md", "results"),
    ]


def test_a_removed_file_is_gone_after_a_way_back(
    engine: Engine, empty_postgres_url: str
) -> None:
    """The tables from before hold one file for each name and version."""
    upgrade(empty_postgres_url, "0050")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO projects (id, name, description, instructions,"
                " makes_repository, lasting_branches, moves_start, notices,"
                " threads_at_work, papers, results, questions, files_at, folders,"
                " links, memory, pinned_size, thread_points_size, archive_size,"
                " skills) VALUES (gen_random_uuid(), 'cars', '', '', false, false,"
                " false, true, 3, '[]', 'auto', 'auto', 'server', '[]', '[]',"
                " 'auto', 4000, 2000, 1000, '\"all\"')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO files (id, project_id, name, belongs_to, size, version,"
                " removed_at, removal) SELECT gen_random_uuid(), projects.id,"
                " 'fees.csv', 'results', old.size, 1, old.gone,"
                " CASE WHEN old.gone IS NOT NULL THEN gen_random_uuid() END"
                " FROM projects, (VALUES (1, now()), (2, now()), (3, NULL))"
                " AS old (size, gone)"
            )
        )
    _downgrade(engine, "0058")
    with engine.connect() as connection:
        assert connection.scalars(text("SELECT size FROM files")).all() == [3]
    upgrade(empty_postgres_url)


def test_what_was_done_before_users_were_kept_names_nobody(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO runs (id, task, state, entered_by, entered_by_id) VALUES"
                " (gen_random_uuid(), 'a', 'opened', 'person', gen_random_uuid())"
            )
        )
    # The revision before this one.
    _downgrade(engine, "0063-1")
    assert "project_changes" not in inspect(engine).get_table_names()
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT entered_by, entered_by_id FROM runs"))
        assert [tuple(one) for one in rows] == [("person", None)]


def test_a_memory_that_was_left_to_the_ai_is_on_auto(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url, "0065")
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO projects (id, name, description, instructions,"
                " makes_repository, lasting_branches, moves_start, notices,"
                " threads_at_work, papers, results, questions, files_at, folders,"
                " links, memory, pinned_size, thread_points_size, directory_size,"
                " archive_size, skills) VALUES (gen_random_uuid(), 'cars', '', '',"
                " false, false, false, true, 3, '[]', 'ai', 'ai', 'server', '[]',"
                " '[]', 'ai', 4000, 2000, 2000, 1000, '\"all\"')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO settings_for_all (is_only, writing_rules,"
                " answer_language, new_project, changed_at) VALUES (true, '', '',"
                ' \'{"memory": "ai", "results": "ai"}\', now())'
            )
        )
    upgrade(empty_postgres_url)
    with engine.connect() as connection:
        (project,) = connection.execute(
            text("SELECT memory, results, questions FROM projects")
        ).all()
        kept = connection.scalar(text("SELECT new_project FROM settings_for_all"))
    # Who confirms and who answers stay as they are.
    assert tuple(project) == ("auto", "ai", "ai")
    assert kept == {"memory": "auto", "results": "ai"}
    _downgrade(engine, "0065")
    upgrade(empty_postgres_url)


def test_an_agent_that_is_paused_goes_on_in_an_older_version(
    engine: Engine, empty_postgres_url: str
) -> None:
    upgrade(empty_postgres_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO runs (id, task, state, entered_by) VALUES"
                " (gen_random_uuid(), 'a', 'running', 'person')"
            )
        )
        for state in ("paused", "waiting"):
            connection.execute(
                text(
                    "INSERT INTO agents (id, run_id, type, has_copy, copy_counts, task,"
                    " state, turn, turn_open, lost_turns, input_tokens, output_tokens)"
                    " SELECT gen_random_uuid(), id, '{}', false, true, :state, :state,"
                    " 1, false, 0, 0, 0 FROM runs"
                ),
                {"state": state},
            )
    _downgrade(engine, "0066")
    with engine.connect() as connection:
        states = connection.execute(text("SELECT task, state FROM agents")).all()
        tasks = connection.execute(
            text(
                "SELECT agents.task, kind, ended FROM tasks"
                " JOIN agents ON agents.id = agent_id"
            )
        ).all()
    assert {tuple(one) for one in states} == {
        ("paused", "ready"),
        ("waiting", "waiting"),
    }
    assert [tuple(one) for one in tasks] == [("paused", "turn", False)]
    upgrade(empty_postgres_url)
