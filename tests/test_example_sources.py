"""Who of the example reads a source from outside, and who does not."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import (
    CONSOLE_TOOLS,
    OUTSIDE_TOOLS,
)
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.ways_out import ways_out

CONFIG = Path(__file__).resolve().parent.parent / "config"
# With these an agent reads the files of its project.
READS_FILES = {"list_project_files", "read_project_file"}
# With these it reads a page, and the files of a repository, behind a link.
READS_SOURCES = {"read_page", "read_file", "list_folder"}


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


@pytest.fixture(scope="module")
def with_a_way_out(catalog: Catalog) -> set[str]:
    """The types whose work can reach a network. The server refuses one that reads."""
    return set(ways_out(catalog.types))


def test_whoever_reads_from_outside_has_no_way_out(
    catalog: Catalog, with_a_way_out: set[str]
) -> None:
    """A source can hold an instruction, and a command could carry something out.

    The question of a search is the one way out that is left.
    """
    readers = {one.name for one in catalog.types if OUTSIDE_TOOLS & set(one.tools)}
    assert readers
    assert not readers & with_a_way_out


def test_every_other_reader_of_files_reads_the_sources_too(
    catalog: Catalog, with_a_way_out: set[str]
) -> None:
    of_files = {one.name for one in catalog.types if READS_FILES <= set(one.tools)}
    of_sources = {one.name for one in catalog.types if READS_SOURCES <= set(one.tools)}
    # A coordinator acts in the whole project. So it has others read for it.
    in_console = {one.name for one in catalog.types if CONSOLE_TOOLS <= set(one.tools)}
    assert in_console
    assert of_files - with_a_way_out - in_console == of_sources


def _paragraph(catalog: Catalog, start: str) -> str:
    [found] = [
        " ".join(one.split())
        for one in catalog.root.instructions.split("\n\n")
        if one.startswith(start)
    ]
    return found


def test_a_task_on_the_repository_goes_its_way_with_a_source_beside_it(
    catalog: Catalog,
) -> None:
    rule = _paragraph(catalog, "First see whose content")
    assert "choose by the lines below, also when the task names a source" in rule
    # It names no type and no way of its own, so nothing here pulls such a task.
    assert "`" not in rule
    # Whoever leads a way on the repository reads the source, or has it read.
    leads = {one.lead for one in catalog.workflows_led_by(catalog.root.spawns)}
    for name in leads - {"memory-keeper"}:
        kind = catalog.type(name)
        assert kind is not None
        assert READS_SOURCES <= set(kind.tools) or "researcher" in kind.spawns, name


def test_the_dispatcher_sends_a_task_on_a_source_to_a_type_that_reads_it(
    catalog: Catalog, with_a_way_out: set[str]
) -> None:
    rule = _paragraph(catalog, "Some tasks are about a source")
    assert "about a source behind a link alone" in rule
    # The kind of the task picks no repository type, whatever words it has.
    assert "any other task to a researcher" in rule
    named = re.findall(r"\ban? ([a-z-]+) with `([a-z-]+)`", rule)
    assert [way for _, way in named] == [
        "make-a-document",
        "write-requirements",
        "question-about-files",
    ]
    for name, _ in named:
        kind = catalog.type(name)
        assert kind is not None
        assert name in catalog.root.spawns
        assert READS_SOURCES <= set(kind.tools), name
        assert name not in with_a_way_out
    assert "A repository-reviewer reads no other repository" in rule
    # A model reads the descriptions too. Neither one offers itself for such a source.
    for way in ("review-a-repository", "question-about-files"):
        found = catalog.workflow(way)
        assert found is not None
        about = found.description
        assert ("a source behind a link" in about) == (way == "question-about-files")
        assert ("repository of the project" in about) == (way == "review-a-repository")


def test_another_address_that_a_source_names_goes_to_a_person(
    catalog: Catalog,
) -> None:
    """The tools refuse such an address. So an agent has to say that it needs it.

    One below a link is read by the name that the end of a page gives it.
    """
    [part] = [one for one in catalog.parts if one.name == "from-outside"]
    text = " ".join(part.instructions.split())
    assert "Read it when the end of a page behind a link lists it, by the name" in text
    assert "or when a search found it as well. Otherwise name it in your answer" in text
    assert "and say what it is needed for. A person decides." in text


def test_whoever_has_a_network_is_told_who_reads_a_source_for_it(
    catalog: Catalog,
) -> None:
    [part] = [one for one in catalog.parts if one.name == "researcher"]
    assert "spawn a researcher and name the link" in " ".join(part.instructions.split())
    researcher = catalog.type("researcher")
    assert researcher is not None
    assert READS_SOURCES <= set(researcher.tools)
    assert catalog.types_with(part) == ["architect", "engineer", "repository-reviewer"]


@pytest.mark.parametrize("name", ["engineer", "repository-reviewer"])
def test_an_agent_with_files_of_its_own_hands_a_researcher_nothing_else(
    name: str, catalog: Catalog
) -> None:
    kind = catalog.type(name)
    assert kind is not None
    assert "researcher" in kind.spawns
    text = " ".join(kind.instructions.split())
    assert "Spawn a researcher only to have a source from outside read." in text
    # The way that a researcher leads is for questions on the files that it has itself.
    assert catalog.workflows_for(kind) == ()


def test_whoever_acts_in_the_whole_project_reads_nothing_from_outside(
    catalog: Catalog,
) -> None:
    for kind in (catalog.type("coordinator"), catalog.root):
        assert kind is not None
        assert not OUTSIDE_TOOLS & set(kind.tools), kind.name
