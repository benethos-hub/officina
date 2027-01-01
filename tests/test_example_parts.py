"""Each shared part of the example goes to the agents that it was written for."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import (
    FOLDING_TOOLS,
    MEMORY_TOOLS,
    AgentType,
)
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.parts import Part
from benethos_officina_server.domain.runs.first_agents import reads_earlier_runs

CONFIG = Path(__file__).resolve().parent.parent / "config"
# Two types can say a short thing in the same words.
LONG = 60


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


def _who_gets(catalog: Catalog, part: Part) -> str:
    """Name the types that get a part, or those that do not when they are fewer."""
    get = catalog.types_with(part)
    others = [one.name for one in catalog.types if one.name not in get]
    names = ", ".join(f"`{name}`" for name in min(get, others, key=len))
    who = f"all but {names}" if len(others) < len(get) else names
    if part.when.repository:
        who += ", when the project has a repository"
    return who


def test_the_readme_says_who_gets_each_part(catalog: Catalog) -> None:
    about = (CONFIG / "README.md").read_text(encoding="utf-8")
    table = about.split("| Part | Who gets it |\n|---|---|\n")[1].split("\n\n")[0]
    assert table.splitlines() == [
        f"| `{part.name}` | {_who_gets(catalog, part)} |" for part in catalog.parts
    ]


def _long_sentences(file: Path) -> set[str]:
    """Return the sentences behind the head of a file, each in one line."""
    text = file.read_text(encoding="utf-8").split("---\n", 2)[2]
    return {
        sentence
        for block in re.split(r"\n\s*\n|\n\s*(?:-|\d\.) ", text)
        for sentence in re.split(r"(?<=[.?!:]) ", " ".join(block.split()))
        if len(sentence) >= LONG
    }


def test_what_three_texts_would_say_is_a_shared_part() -> None:
    said: Counter[str] = Counter()
    for folder in ("agent-types", "checks", "parts", "workflows"):
        for file in (CONFIG / folder).glob("*.md"):
            said.update(_long_sentences(file))
    assert said
    assert [one for one, times in said.items() if times > 2] == []


@pytest.mark.parametrize(
    ("parts", "can"),
    [
        (("commands",), lambda kind: "run_command" in kind.tools),
        (
            ("copy-to-change", "copy-to-read"),
            lambda kind: "run_command" in kind.tools,
        ),
        (("network", "no-network"), lambda kind: "run_command" in kind.tools),
        (("push",), lambda kind: kind.remote),
        (("from-outside",), lambda kind: "read_page" in kind.tools),
        (
            ("researcher",),
            lambda kind: kind.network and "researcher" in kind.spawns,
        ),
        (("adviser",), lambda kind: "adviser" in kind.spawns),
    ],
)
def test_an_agent_that_can_do_something_is_told_how_once(
    parts: tuple[str, ...], can: Callable[[AgentType], bool], catalog: Catalog
) -> None:
    told = Counter(
        name
        for part in catalog.parts
        if part.name in parts
        for name in catalog.types_with(part)
    )
    assert told == Counter(one.name for one in catalog.types if can(one))


def test_an_agent_with_a_memory_is_told_how_to_use_it(catalog: Catalog) -> None:
    [every] = [one for one in catalog.parts if one.name == "memory"]
    with_tools = {one.name for one in catalog.types if MEMORY_TOOLS & set(one.tools)}
    assert set(catalog.types_with(every)) == with_tools
    for tool, name in (
        ("search_memory", "memory-reads"),
        ("mark_point", "memory-marks"),
        ("take_in_point", "memory-spawns"),
    ):
        [part] = [one for one in catalog.parts if one.name == name]
        assert f"`{tool}`" in part.instructions
        have_it = {one.name for one in catalog.types if tool in one.tools}
        # A coordinator marks and decides for the whole project. Its own file says how.
        without = {"coordinator"} if name != "memory-reads" else set()
        assert set(catalog.types_with(part)) == have_it - without


def test_a_coordinator_that_folds_is_told_no_rules_of_other_agents(
    catalog: Catalog,
) -> None:
    coordinator = catalog.type("coordinator")
    assert coordinator is not None
    tools = tuple(one for one in coordinator.tools if one in FOLDING_TOOLS)
    folds = coordinator.model_copy(update={"tools": tools})
    for part in catalog.parts:
        if part.name in ("memory-marks", "memory-spawns"):
            assert not part.when.fits(folds, repository=True)


def test_a_later_run_of_a_thread_is_told_the_same(catalog: Catalog) -> None:
    for kind in catalog.types:
        for has in (True, False):
            told = catalog.parts_for(kind, repository=has)
            later = catalog.parts_for(reads_earlier_runs(kind), repository=has)
            assert later == told
