"""What the texts say of the types of the example is true of them."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import get_args

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType, Tool
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_worker.commands.check import by_rules

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
ON_THE_MEMORY = ROOT / "packages/frontend/src/views/AboutMemory.tsx"
# No file names these among its tools. They come with what else stands in its head.
SPAWNING = {"spawn_agent", "answer_agent"}
LOADING = {"load_skill", "read_skill_file"}
EVERY = {*get_args(Tool), *SPAWNING, *LOADING, "ask_above"}


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


def _texts(catalog: Catalog) -> Iterator[tuple[str, AgentType, str]]:
    """Yield each text for an agent with its name and the type that gets it."""
    for kind in catalog.types:
        yield kind.name, kind, kind.instructions
    for choice in catalog.workflows_led_by([one.name for one in catalog.types]):
        workflow, lead = catalog.workflow(choice.name), catalog.type(choice.lead)
        assert workflow is not None
        assert lead is not None
        yield workflow.name, lead, workflow.instructions


def _lacking(kind: AgentType, text: str) -> set[str]:
    """Return the tools that a text names and that agents of a type do not get."""
    tools = {*kind.tools, "ask_above"}
    if kind.spawns:
        tools |= SPAWNING
    if kind.skills:
        tools |= LOADING
    return (set(re.findall(r"`([a-z_]+)`", text)) & EVERY) - tools


def _commands_in(text: str) -> list[str]:
    """Return the commands that a text names, such as ``git log``."""
    return re.findall(r"`((?:git|python|uv) [^`]+)`", text)


def _to_spawn(text: str) -> set[str]:
    """Return the types that a text says to spawn, as in "Spawn one reviewer"."""
    return set(re.findall(r"[Ss]pawn\s+one\s+(?:more\s+)?([a-z-]+)", text))


def test_no_text_names_a_tool_that_its_agent_lacks(catalog: Catalog) -> None:
    for name, kind, text in _texts(catalog):
        assert _lacking(kind, text) == set(), name
    # Without its tools the same text would be wrong.
    bare = catalog.root.model_copy(update={"tools": (), "spawns": ()})
    assert _lacking(bare, "Use `list_points` or `spawn_agent`, not `begin_from`.") == {
        "list_points",
        "spawn_agent",
    }


def test_no_text_names_a_command_that_the_check_of_its_agent_refuses(
    catalog: Catalog,
) -> None:
    named = []
    for name, kind, text in _texts(catalog):
        check = catalog.check_of(kind)
        for command in _commands_in(text):
            assert check is not None, name
            verdict = by_rules(check, command)
            assert verdict is None or verdict.decision == "allow", (name, command)
            named.append(command)
    assert "git fetch --tags origin" in named


def test_a_workflow_spawns_what_its_lead_may_spawn(catalog: Catalog) -> None:
    asked = {name: _to_spawn(text) for name, _, text in _texts(catalog)}
    assert asked["change-in-a-repository"] == {"change-reviewer"}
    for name, kind, text in _texts(catalog):
        # The dispatcher spawns one agent of any type.
        assert _to_spawn(text) - {"agent"} <= set(kind.spawns), name


def test_the_dispatcher_has_a_line_for_each_way(catalog: Catalog) -> None:
    root = catalog.root
    text = " ".join(root.instructions.split())
    leads = {one.name: one.lead for one in catalog.workflows_led_by(root.spawns)}
    pairs = re.findall(r"\ban? ([a-z-]+) with `([a-z-]+)`", text)
    assert pairs == [(leads[way], way) for _, way in pairs]
    assert leads.keys() <= set(re.findall(r"`([a-z-]+)`", text))
    # Also the types that lead no workflow.
    assert set(root.spawns) == set(re.findall(r"\ban? ([a-z-]+) with(?:out)?\b", text))


def test_the_page_on_the_memory_names_who_does_not_read_all(catalog: Catalog) -> None:
    page = " ".join(ON_THE_MEMORY.read_text(encoding="utf-8").split())
    few = page.split("<dt>None of it</dt>")[1].split(". ")[0]
    named = re.findall(r"\bthe ([a-z-]+)", few)
    reach = {one.name: one.memory for one in catalog.types if one.memory != "all"}
    assert sorted(named) == sorted(reach)
    # "The first three see what the agent above them holds."
    assert [reach[name] for name in named] == ["parent"] * 3 + ["own", "none"]
