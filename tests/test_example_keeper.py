"""The parts of the example that keep the memory of a project in order fit together."""

from __future__ import annotations

from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import (
    MEMORY_TOOLS,
    SAVING_TOOLS,
    AgentType,
)
from benethos_officina_server.domain.catalog import Catalog, read_catalog

CONFIG = Path(__file__).resolve().parent.parent / "config"
# What an agent does to its own points, and what it only reads.
OWN = {"mark_point", "change_point", "take_back_point"}
READING = {"search_memory", "list_points", "read_point"}


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


@pytest.fixture(scope="module")
def keeper(catalog: Catalog) -> AgentType:
    keeper = catalog.type("memory-keeper")
    assert keeper is not None
    return keeper


def test_a_keeper_offers_and_decides_on_nothing(
    catalog: Catalog, keeper: AgentType
) -> None:
    assert MEMORY_TOOLS & set(keeper.tools) == OWN | READING
    # The coordinator takes entries in and out, and nobody else does.
    takes_out = [one.name for one in catalog.types if "mark_out_of_date" in one.tools]
    assert takes_out == ["coordinator"]
    ways = catalog.workflows_led_by([keeper.name])
    assert [one.name for one in ways] == ["go-through-the-memory"]


def test_a_keeper_reads_the_repository_and_leaves_nothing_in_it(
    catalog: Catalog, keeper: AgentType
) -> None:
    assert (keeper.workplace, keeper.keeps_work) == ("own", False)
    assert (keeper.network, keeper.remote, keeper.spawns) == (False, False, ())
    changing = {"write_file", "change_file", "write_in_temp"} | SAVING_TOOLS
    assert not changing & set(keeper.tools)
    check = catalog.check_of(keeper)
    assert check is not None
    assert (check.name, check.person) == ("reading", False)


def test_a_keeper_asks_only_what_the_files_leave_open(catalog: Catalog) -> None:
    workflow = catalog.workflow("go-through-the-memory")
    assert workflow is not None
    text = " ".join(workflow.instructions.split())
    # Two entries that speak against each other are no question by themselves.
    assert "Look into the files and the history before you ask." in text
    assert "Only what they leave open is a question." in text
