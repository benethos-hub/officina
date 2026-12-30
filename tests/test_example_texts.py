"""The texts of the example name no tool that their agent lacks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType, Tool
from benethos_officina_server.domain.catalog import Catalog, read_catalog

CONFIG = Path(__file__).resolve().parent.parent / "config"
# No file names these among its tools. They come with what else stands in its head.
SPAWNING = {"spawn_agent", "answer_agent"}
LOADING = {"load_skill", "read_skill_file"}
EVERY = {*get_args(Tool), *SPAWNING, *LOADING, "ask_above"}


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


def _lacking(kind: AgentType, text: str) -> set[str]:
    """Return the tools that a text names and that agents of a type do not get."""
    tools = {*kind.tools, "ask_above"}
    if kind.spawns:
        tools |= SPAWNING
    if kind.skills:
        tools |= LOADING
    return (set(re.findall(r"`([a-z_]+)`", text)) & EVERY) - tools


def test_the_text_of_a_type_names_no_tool_that_its_agents_lack(
    catalog: Catalog,
) -> None:
    lacking = {one.name: _lacking(one, one.instructions) for one in catalog.types}
    assert {name: tools for name, tools in lacking.items() if tools} == {}
    # Without its tools the same text would be wrong.
    bare = catalog.root.model_copy(update={"tools": (), "spawns": ()})
    assert _lacking(bare, "Use `list_points` or `spawn_agent`, not `begin_from`.") == {
        "list_points",
        "spawn_agent",
    }


def test_a_workflow_names_no_tool_that_its_lead_lacks(catalog: Catalog) -> None:
    for choice in catalog.workflows_led_by([one.name for one in catalog.types]):
        workflow, lead = catalog.workflow(choice.name), catalog.type(choice.lead)
        assert workflow is not None
        assert lead is not None
        assert _lacking(lead, workflow.instructions) == set(), workflow.name
