"""The parts of the example that make a document for a person fit together."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.texts import is_file_name
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.skills import Skill

ROOT = Path(__file__).resolve().parent.parent
LIBRARIES = ROOT / "containers" / "images" / "sandbox" / "libraries.in"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(ROOT / "config")


@pytest.fixture(scope="module")
def writer(catalog: Catalog) -> AgentType:
    return _type(catalog, "writer")


@pytest.fixture(scope="module")
def skill(catalog: Catalog, writer: AgentType) -> Skill:
    (skill,) = (
        one
        for one in catalog.skills.for_type(writer, "all")
        if one.name == "word-document"
    )
    return skill


def _type(catalog: Catalog, name: str) -> AgentType:
    kind = catalog.type(name)
    assert kind is not None
    return kind


def test_a_writer_leaves_files_of_the_project_and_nothing_else(
    catalog: Catalog, writer: AgentType
) -> None:
    # It reads a copy of the repository. Nothing that it changes there gets anywhere.
    assert (writer.workplace, writer.keeps_work) == ("own", False)
    assert (writer.network, writer.remote) == (False, False)
    assert "write_file" not in writer.tools
    assert {"save_result", "save_text", "change_project_file"} <= set(writer.tools)
    workflow = catalog.workflow("make-a-document")
    assert workflow is not None
    assert workflow.lead == writer.name


def test_a_writer_sees_how_a_new_file_is_named(writer: AgentType) -> None:
    """The words of a person seldom hold a name. The tools refuse one with a space."""
    (example,) = re.findall(r"`([^`]+\.xlsx)`", writer.instructions)
    assert is_file_name(example)


def test_a_writer_looks_at_a_picture_before_it_saves_it(writer: AgentType) -> None:
    """A chart that is wrong should not become a result first."""
    assert {"read_file", "write_in_temp"} <= set(writer.tools)
    text = " ".join(writer.instructions.split())
    assert "Look at a picture before you save it, with `read_file`" in text


def test_a_writer_has_the_tools_that_the_skill_for_word_names(
    writer: AgentType, skill: Skill
) -> None:
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", skill.instructions))
    assert {"fetch_project_file", "save_result"} <= named
    assert named <= set(writer.tools)


def test_the_image_holds_what_a_writer_needs(writer: AgentType, skill: Skill) -> None:
    """Its commands have no network, so it can add nothing."""
    lines = LIBRARIES.read_text(encoding="utf-8").splitlines()
    held = {re.split(r"[\[=<>]", one)[0] for one in lines if not one.startswith("#")}
    assert skill.python_packages
    assert set(skill.python_packages) <= held
    named = set(re.findall(r"python-docx|openpyxl|matplotlib", writer.instructions))
    assert len(named) == 3
    assert named <= held


def test_whoever_checks_a_document_can_open_it(
    catalog: Catalog, writer: AgentType
) -> None:
    assert writer.spawns == ("reviewer", "web-researcher")
    reviewer, asks_the_web = (_type(catalog, name) for name in writer.spawns)
    # It looks at a source itself, also at a page that a search for the writer found.
    assert {"read_project_file", "read_page"} <= set(reviewer.tools)
    assert "search_web" not in reviewer.tools
    # And the one that asks the web opens no file of the project or the repository.
    assert "search_web" in asks_the_web.tools
    assert not {"read_file", "read_project_file"} & set(asks_the_web.tools)
