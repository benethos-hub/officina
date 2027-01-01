"""What agents began with of the catalog stands in the database once."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest

from benethos_officina_common.states import AgentState
from benethos_officina_server.data.storage.address import StorageError
from benethos_officina_server.data.storage.catalog_entries import id_of
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.shared.records import Agent, NewAgent

BeginRun = Callable[..., Awaitable[UUID]]


def _below(above: Agent, **began_with: Any) -> NewAgent:
    """Return a child that begins with something else than the agent above it."""
    fields = {"type": above.type, "workflow": None, "check": None} | began_with
    return NewAgent(
        id=uuid4(),
        run_id=above.run_id,
        parent_id=above.id,
        workplace=None,
        task="a part",
        **fields,
    )


async def _add(database: Database, agent: NewAgent) -> None:
    async with database.transaction() as data:
        await data.agents.add(agent, AgentState.READY)


async def test_the_same_content_is_stored_once(
    begin_run: BeginRun,
    stored_runs: StoredRuns,
    catalog: Catalog,
    database: Database,
    tables: str,
) -> None:
    (first,) = await stored_runs.agents(await begin_run("a task"))
    (second,) = await stored_runs.agents(await begin_run("another task"))
    assert first.type == second.type == catalog.root
    (workflow,), (check,) = catalog.workflows, catalog.checks
    await _add(database, _below(first, workflow=workflow, check=check))
    await _add(database, _below(first, workflow=workflow))
    # The file of the type was changed since.
    changed = first.type.model_copy(update={"instructions": "Read everything."})
    await _add(database, _below(first, type=changed))
    agents = await stored_runs.agents(first.run_id)
    assert [(one.type, one.workflow, one.check) for one in agents] == [
        (catalog.root, None, None),
        (catalog.root, workflow, check),
        (catalog.root, workflow, None),
        (changed, None, None),
    ]
    with psycopg.connect(tables) as connection:
        found = connection.execute("SELECT id, kind, name FROM catalog_entries")
        assert set(found.fetchall()) == {
            (id_of(catalog.root), "agent_type", "dispatcher"),
            (id_of(changed), "agent_type", "dispatcher"),
            (id_of(workflow), "workflow", "read-twice"),
            (id_of(check), "check", "careful"),
        }


async def test_an_entry_is_read_once(
    begin_run: BeginRun, stored_runs: StoredRuns
) -> None:
    (first,) = await stored_runs.agents(await begin_run("a task"))
    (second,) = await stored_runs.agents(await begin_run("another task"))
    assert first.type is second.type


async def test_an_entry_that_was_taken_back_is_stored_again(
    begin_run: BeginRun, stored_runs: StoredRuns, database: Database
) -> None:
    (root,) = await stored_runs.agents(await begin_run("a task"))
    changed = root.type.model_copy(update={"instructions": "Read everything."})
    child = _below(root, type=changed)
    with pytest.raises(KeyError):
        async with database.transaction() as data:
            await data.agents.add(child, AgentState.READY)
            # From now on the server knows the entry.
            assert await data.agents.one(child.id) is not None
            raise KeyError
    await _add(database, child)
    assert [one.type for one in await stored_runs.agents(root.run_id)] == [
        root.type,
        changed,
    ]


@pytest.mark.parametrize(
    ("kind", "content", "said"),
    [
        ("agent_type", """content || '{"gone": true}'""", "an agent type"),
        ("agent_type", """content || '{"tools": ["gone"]}'""", "an agent type"),
        ("agent_type", "content - 'model'", "an agent type"),
        ("workflow", """content || '{"gone": true}'""", "a workflow"),
        ("check", """content || '{"gone": true}'""", "a check"),
    ],
    ids=[
        "a field that is gone",
        "a tool that is gone",
        "a field that is new",
        "a workflow",
        "a check",
    ],
)
async def test_a_database_with_an_entry_that_does_not_fit_is_refused(
    kind: str,
    content: str,
    said: str,
    begin_run: BeginRun,
    stored_runs: StoredRuns,
    catalog: Catalog,
    database: Database,
    tables: str,
) -> None:
    (root,) = await stored_runs.agents(await begin_run("a task"))
    (workflow,), (check,) = catalog.workflows, catalog.checks
    await _add(database, _below(root, workflow=workflow, check=check))
    await database.look_at_tables()
    with psycopg.connect(tables) as connection:
        change = f"UPDATE catalog_entries SET content = {content} WHERE kind = %s"
        connection.execute(change, (kind,))
    with pytest.raises(StorageError) as refused:
        await database.look_at_tables()
    assert str(refused.value) == (
        "The database belongs to another version of the server. It holds"
        f" {said} that this server cannot read. Make a new database."
    )
