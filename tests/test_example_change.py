"""The parts of the example that change a repository fit together."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import SAVING_TOOLS, AgentType
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.shared.settings import Settings

CONFIG = Path(__file__).resolve().parent.parent / "config"
FILES = {"read_file", "list_folder", "write_file", "change_file", "write_in_temp"}


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


def _type(catalog: Catalog, name: str) -> AgentType:
    kind = catalog.type(name)
    assert kind is not None
    return kind


def _text(catalog: Catalog, name: str) -> str:
    workflow = catalog.workflow(name)
    assert workflow is not None
    return " ".join(workflow.instructions.split())


def test_the_dispatcher_knows_each_way_for_a_change(catalog: Catalog) -> None:
    ways = [one.name for one in catalog.workflows_led_by(["engineer"])]
    assert ways == [
        "change-in-a-repository",
        "change-in-parts",
        "mend-a-fault",
        "prepare-a-release",
        "refresh-dependencies",
    ]
    designed = [one.name for one in catalog.workflows_led_by(["architect"])]
    assert designed == ["change-with-a-design"]
    assert {"engineer", "architect"} <= set(catalog.root.spawns)
    text = " ".join(catalog.root.instructions.split())
    for name in ("change-in-a-repository", "change-in-parts", "change-with-a-design"):
        assert f"`{name}`" in text
    assert "When your task names a workflow, take that one." in text
    # In doubt it takes the small one.
    assert "When you are unsure, name `change-in-a-repository`." in text


def test_a_fault_is_shown_before_it_is_mended(catalog: Catalog) -> None:
    text = _text(catalog, "mend-a-fault")
    shown = text.index("show the fault with a test that fails because of it")
    assert shown < text.index("**Find.**") < text.index("**Mend.**")
    # It can end well without a change.
    assert "When you cannot show it after a few tries, change nothing." in text
    # A search for the words of the fault does not find it where other words say it.
    assert "read the places that work out the same kind of thing" in text
    # A task names the file that a person saw the fault in. The same mistake in another
    # file was left for that reason.
    assert "The task is about the fault and not about the file" in text
    assert "also in one that the task does not name" in text
    assert "Name another fault that you notice, and leave it." in text
    # An agent words its answer by the sentence that says what the answer holds. A
    # wish in one of the stages did not reach it.
    closing = text.split("Answer with ")[1]
    assert "which places you read for the same mistake" in closing


def test_the_text_of_a_request_says_nothing_of_who_wrote_it(catalog: Catalog) -> None:
    request = catalog.workflow_of_server("request-to-merge")
    assert request is not None
    text = " ".join(request.instructions.split())
    assert "Begin without a heading, since the request has a title." in text
    # A text said which months had been wrong, which no commit says, and named one of
    # two new tests.
    assert "also nothing that you conclude from them yourself" in text
    assert "Name each test that the commits add." in text
    # The text on the system asks every agent to say what it checked. The type takes
    # this text out of that, since an agent reads it right after the system.
    system = " ".join((catalog.system or "").split())
    assert "say what you did, what you checked" in system
    writer = catalog.type(request.lead)
    assert writer is not None
    own = " ".join(writer.instructions.split())
    assert "The text that you end with is no answer to the one who gave you" in own
    assert "what you did, what you checked or what you could not check" in own


def test_an_engineer_has_parts_built_and_brought_together(catalog: Catalog) -> None:
    engineer = _type(catalog, "engineer")
    stages = ("change-reviewer", "builder", "package-integrator")
    # Neither a researcher nor an adviser is a stage of a way. The type says when one
    # is needed.
    assert engineer.spawns == (*stages, "researcher", "adviser")
    text = _text(catalog, "change-in-parts")
    for name in stages:
        assert f"`{name}`" in text
    # The small way needs none of the new ones.
    small = _text(catalog, "change-in-a-repository")
    assert "builder" not in small
    assert "package-integrator" not in small


def test_a_builder_works_alone_and_an_integrator_in_the_copy_above(
    catalog: Catalog,
) -> None:
    engineer = _type(catalog, "engineer")
    builder = _type(catalog, "builder")
    integrator = _type(catalog, "package-integrator")
    assert (builder.workplace, integrator.workplace) == ("own", "parent")
    for kind in (builder, integrator):
        assert kind.keeps_work
        assert kind.spawns == ()
        assert {*FILES, "run_command"} <= set(kind.tools) < set(engineer.tools)
        # What lasts comes into the project through the engineer alone.
        assert not {"save_result", "save_text", "change_project_file"} & set(kind.tools)
        assert (kind.network, kind.remote) == (True, False)
        assert (kind.checks, kind.model) == (engineer.checks, "default")
    # No skill says how work is brought together.
    assert (builder.skills, integrator.skills) == (engineer.skills, ())


def test_whoever_checks_a_change_cannot_change_it(catalog: Catalog) -> None:
    reviewers = [
        one
        for one in catalog.types
        if one.name.endswith("reviewer") and "run_command" in one.tools
    ]
    assert {"change-reviewer", "integration-reviewer"} <= {
        one.name for one in reviewers
    }
    assert {one.checks for one in reviewers} == {"reading"}


def test_whoever_gets_a_task_can_read_the_files_that_it_names(catalog: Catalog) -> None:
    # A task can name a file of the project. The one who searches the web knows none,
    # and an adviser sees its question alone.
    reads = {
        one.name
        for one in catalog.types
        if {"list_project_files", "read_project_file"} <= set(one.tools)
    }
    for kind in catalog.types:
        if kind.name in reads:
            assert set(kind.spawns) - {"web-researcher", "adviser"} <= reads, kind.name


def test_an_architect_has_its_design_built_and_builds_nothing(catalog: Catalog) -> None:
    architect = _type(catalog, "architect")
    engineer = _type(catalog, "engineer")
    stages = ("engineer", "researcher", "web-researcher")
    # An adviser is no stage of a way. The type says when it is asked.
    assert architect.spawns == (*stages, "adviser")
    text = _text(catalog, "change-with-a-design")
    ways = ("change-in-a-repository", "change-in-parts")
    for name in (*stages, *ways):
        assert f"`{name}`" in text
    # An engineer and a researcher lead others too. None of them builds a design.
    assert tuple(one.name for one in catalog.workflows_for(architect)) == ways
    # Its work and that of the engineer meet in its own copy.
    assert (architect.workplace, architect.keeps_work) == ("own", True)
    assert (architect.network, architect.remote) == (True, True)
    assert (architect.checks, architect.skills) == (engineer.checks, engineer.skills)
    assert architect.model == "default"
    # It decides on what the engineer marked, as the engineer does with its reviewer.
    assert {"read_child", "take_in_point", "leave_points"} <= set(architect.tools)
    # A restriction of the design is no use when the reviewer does not know it.
    for way in ("change-in-a-repository", "change-in-parts"):
        assert "its restrictions belong to the task" in _text(catalog, way)
    # Nobody waits for a person who did not ask for that.
    assert "without waiting for a person" in text


def test_a_design_alone_goes_to_an_architect_where_it_can_work(
    catalog: Catalog,
) -> None:
    text = catalog.root.instructions
    (line,) = re.findall(r"(?ms)^- (A design or an architecture .*?)^- ", text)
    line = " ".join(line.split())
    assert "alone or before anything is built: an architect" in line
    # The worker tells an agent of a project without a repository that there is none. An
    # architect has nothing to commit its design to there.
    assert "When the project has no repository, a writer" in line
    assert re.findall("`(.*?)`", line) == ["change-with-a-design", "make-a-document"]
    # The name of the workflow fits a change with a design too that is there already.
    assert "To build a design that is there already is a change." in line
    # It is told of the types too, with a sentence on each.
    architect = _type(catalog, "architect")
    assert "Unless the design alone is asked for" in architect.description


def test_a_design_that_waits_for_a_person_is_a_result_too(catalog: Catalog) -> None:
    architect = _type(catalog, "architect")
    _, stops = _text(catalog, "change-with-a-design").split("Stop here instead when ")
    # A task for a design alone asks nobody to build it.
    alone = "your task asks for a design or an architecture and for nothing else"
    own = " ".join(architect.instructions.split())
    assert stops.startswith(alone)
    assert f"Stop after it only when {alone}" in own
    # The file in the repository comes first, so that the result is a copy of it. A text
    # that an agent saves is none.
    assert stops.index("Commit the design") < stops.index("`save_result`")
    assert SAVING_TOOLS & set(architect.tools) == {"save_result"}
    assert "Save no file but such a design to the project." in own
    # The coordinator asks no thread for copies, and it need not ask for this one.
    leads = " ".join(_type(catalog, "coordinator").instructions.split())
    assert "A thread that stops after a design saves a copy of it by itself." in leads


def test_the_longest_way_fits_into_the_levels_of_a_tree(catalog: Catalog) -> None:
    def ways(name: str, above: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
        assert name not in above, f"{name} comes back below itself"
        way = (*above, name)
        found = [
            one for below in _type(catalog, name).spawns for one in ways(below, way)
        ]
        return found or [way]

    depth = Settings.model_fields["tree_depth"].default
    all_ways = ways(catalog.root.name)
    assert ("dispatcher", "architect", "engineer", "builder") in all_ways
    # A researcher that reads a source for the engineer there stands at the last
    # level. The server tells it to do the work itself, and it can.
    cut = {way[:depth] for way in all_ways if len(way) > depth}
    assert cut == {("dispatcher", "architect", "engineer", "researcher")}
