"""What the texts say of the types of the example is true of them."""

from __future__ import annotations

import inspect
import re
from collections import Counter
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any, get_args
from zipfile import ZipFile

import openpyxl
import pytest
from openpyxl.chart import BarChart, Reference

from benethos_officina_common.descriptions.agent_types import (
    CHANGING_TOOLS,
    OUTSIDE_TOOLS,
    AgentType,
    Tool,
)
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_worker.commands.check import by_rules
from benethos_officina_worker.turns import agent

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
ON_THE_MEMORY = ROOT / "packages/frontend/src/views/AboutMemory.tsx"
# No file names these among its tools. They come with what else stands in its head.
SPAWNING = {"spawn_agent", "answer_agent"}
LOADING = {"load_skill", "read_skill_file"}
EVERY = {*get_args(Tool), *SPAWNING, *LOADING, "ask_above"}
# The heads of two tables in the README of the folder.
CHECKS = "Check | Types | What it is for"
WAYS = "What is wanted | Workflow | Who works"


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
    for part in catalog.parts:
        for kind in catalog.types:
            if kind.name in catalog.types_with(part):
                yield f"{part.name} for {kind.name}", kind, part.instructions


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


def _named_in(file: Path, begin: str, end: str) -> set[str]:
    """Return what stands in backticks in the part of a sentence between two others."""
    text = " ".join(file.read_text(encoding="utf-8").split())
    [part] = re.findall(f"{re.escape(begin)}([^.]*?){re.escape(end)}", text)
    return set(re.findall(r"`([a-z_-]+)`", part))


def _rows(head: str) -> dict[str, list[set[str]]]:
    """Return a table of the README of the folder, by the first name of each row.

    Of each cell only what stands in backticks counts.
    """
    text = (CONFIG / "README.md").read_text(encoding="utf-8")
    table = text.split(f"| {head} |\n")[1].split("\n\n")[0]
    rows = {}
    for line in table.splitlines()[1:]:
        cells = [set(re.findall(r"`([a-z-]+)`", cell)) for cell in line.split(" | ")]
        rows[re.findall(r"`([a-z-]+)`", line)[0]] = cells
    return rows


def _marks_of(chart: Any, names: set[str]) -> Counter[str]:
    """Count the marks with these names that say no in the file of a chart."""
    book, written = openpyxl.Workbook(), BytesIO()
    fees: Any = book.active
    for hour in range(4):
        fees.append([hour, hour * 150])
    chart.add_data(Reference(fees, min_col=2, min_row=1, max_row=4))
    fees.add_chart(chart)
    book.save(written)
    text = ZipFile(written).read("xl/charts/chart1.xml").decode()
    found = re.findall(r'<(\w+) val="0"', text)
    return Counter(one for one in found if one in names)


def _titled_chart() -> Any:
    chart: Any = BarChart()
    chart.title = "Fees"
    chart.x_axis.title, chart.y_axis.title = "Hours", "Cents"
    return chart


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


def test_the_dispatcher_hands_on_what_a_person_gave_and_no_more(
    catalog: Catalog,
) -> None:
    """The worker tells it of files and links, and to name them in a task.

    Each agent below it is told of those that it can open, and some can open none.
    """
    text = " ".join(catalog.root.instructions.split())
    # The server writes the files of a text behind its words.
    assert "all of them and unchanged, with the files that came with them" in text
    assert "no other file or link of the project" in text
    # In a second run it handed on the words of the first one.
    assert "the words of the task of this run" in text
    # The dispatcher put the day in front of the words, and behind them.
    assert "begins with their first word and ends with their last" in text
    # Each agent is told the day in its first message, as the dispatcher is.
    assert "no date," in text
    assert "It is told the day and which files and links it can open." in text


def test_an_answer_keeps_each_of_its_parts_on_its_way_to_the_person(
    catalog: Catalog,
) -> None:
    system = " ".join((catalog.system or "").split())
    assert "When your instructions name what the answer holds" in system
    text = " ".join(catalog.root.instructions.split())
    assert "Pass on each part of it, also one that the person did not ask for" in text
    assert "you do not shorten it" in text


def test_a_way_that_a_task_names_is_taken_for_no_skill(catalog: Catalog) -> None:
    system = " ".join((catalog.system or "").split())
    assert "A way is no skill, so do not look for a skill of its name." in system
    # The text names the words under which the worker hands an agent its way.
    assert 'below "Work in this way"' in system
    assert "Work in this way. It is the workflow" in inspect.getsource(agent)


def test_the_readmes_name_the_types_that_may_do_more(catalog: Catalog) -> None:
    about = CONFIG / "README.md"
    network = {one.name for one in catalog.types if one.network}
    named = _named_in(ROOT / "README.md", "Of the types of the example ", " have it,")
    assert named == network
    every_skill = {one.name for one in catalog.types if one.skills == "all"}
    assert _named_in(about, "The types ", " may use every skill.") == every_skill
    # What these read of the memory could leave with a question or a command.
    web = {one.name for one in catalog.types if OUTSIDE_TOOLS & set(one.tools)}
    near = {one.name for one in catalog.types if one.memory in {"own", "none"}}
    far = _named_in(about, "The example says otherwise for ", ".")
    assert far == (network | web) - near


def test_the_readme_names_the_checks_and_the_skills(catalog: Catalog) -> None:
    checks = {name: types for name, (_, types, _) in _rows(CHECKS).items()}
    assert checks == {
        check.name: {one.name for one in catalog.types if one.checks == check.name}
        for check in catalog.checks
    }
    skills = list(_rows("Skill | What it does"))
    assert skills == [one.name for one in catalog.skills.every]


def test_the_readme_has_a_row_for_each_way(catalog: Catalog) -> None:
    ways = {name: who for name, (_, _, who) in _rows(WAYS).items()}
    chosen = catalog.workflows_led_by(catalog.root.spawns)
    assert ways.keys() == {one.name for one in chosen}
    for one in chosen:
        lead = catalog.type(one.lead)
        assert lead is not None
        # A row names the lead, those that it spawns and the skill that it works by.
        others = {
            lead.name,
            *lead.spawns,
            *(skill.name for skill in catalog.skills.every),
        }
        assert lead.name in ways[one.name] <= others, one.name


def test_the_readme_names_the_tools_that_need_a_workplace() -> None:
    about = CONFIG / "README.md"
    named = _named_in(about, "A type that names ", " without a workplace is refused")
    assert named == CHANGING_TOOLS


def test_the_page_on_the_memory_names_who_does_not_read_all(catalog: Catalog) -> None:
    page = " ".join(ON_THE_MEMORY.read_text(encoding="utf-8").split())
    few = page.split("<dt>None of it</dt>")[1].split(". ")[0]
    named = re.findall(r"\bthe ([a-z-]+)", few)
    reach = {one.name: one.memory for one in catalog.types if one.memory != "all"}
    # The page is about projects, and a chat belongs to none.
    del reach["chat-partner"]
    # The server hands this one the lines of all entries.
    del reach["directory-writer"]
    # This one puts confirmed work into words. The server alone starts it.
    del reach["request-writer"]
    assert sorted(named) == sorted(reach)
    # "The first three see what the agent above them holds."
    assert [reach[name] for name in named] == ["parent"] * 3 + ["own", "none"]


def test_the_writer_sets_what_openpyxl_leaves_out_of_a_chart(catalog: Catalog) -> None:
    writer = catalog.type("writer")
    assert writer is not None
    told = set(re.findall(r"`(\w+) = (?:False|None)`", writer.instructions))
    assert told == {"delete", "overlay", "varyColors", "legend"}
    # Excel reads a mark that is missing as a yes. When openpyxl writes them by itself,
    # the passage can go.
    assert not _marks_of(_titled_chart(), told)
    chart = _titled_chart()
    chart.x_axis.delete = chart.y_axis.delete = False
    for one in (chart, chart.x_axis, chart.y_axis):
        one.title.overlay = False
    chart.varyColors, chart.legend = False, None
    assert _marks_of(chart, told) == {"delete": 2, "overlay": 3, "varyColors": 1}
