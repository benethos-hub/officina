"""Who of the example reads a source from outside, and who does not."""

from __future__ import annotations

from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import OUTSIDE_TOOLS
from benethos_officina_server.domain.catalog import Catalog, read_catalog

CONFIG = Path(__file__).resolve().parent.parent / "config"
# With these an agent reads the files of its project.
READS_FILES = {"list_project_files", "read_project_file"}
# With these it reads a page, and the files of a repository, behind a link.
READS_SOURCES = {"read_page", "read_file", "list_folder"}


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


def _with_a_way_out(catalog: Catalog) -> set[str]:
    """Name the types whose work can reach a network.

    Such a type has a network or a remote itself, or it may spawn an agent with a way
    out. Or it works in the folder of one, which can run what lies there.
    """
    found: set[str] = set()
    out = {one.name for one in catalog.types if one.network or one.remote}
    while found != out:
        found = set(out)
        for above in catalog.types:
            for below in map(catalog.type, above.spawns):
                assert below is not None
                if below.name in out:
                    out.add(above.name)
                elif above.name in out and below.workplace == "parent":
                    out.add(below.name)
    return out


def test_whoever_reads_from_outside_has_no_way_out(catalog: Catalog) -> None:
    """A source can hold an instruction, and a command could carry something out.

    The question of a search is the one way out that is left.
    """
    readers = {one.name for one in catalog.types if OUTSIDE_TOOLS & set(one.tools)}
    assert readers
    assert not readers & _with_a_way_out(catalog)


def test_every_other_reader_of_files_reads_the_sources_too(catalog: Catalog) -> None:
    of_files = {one.name for one in catalog.types if READS_FILES <= set(one.tools)}
    of_sources = {one.name for one in catalog.types if READS_SOURCES <= set(one.tools)}
    # A coordinator acts in the whole project. So it has others read for it.
    assert of_files - _with_a_way_out(catalog) - of_sources == {"coordinator"}


def test_another_address_that_a_source_names_goes_to_a_person(
    catalog: Catalog,
) -> None:
    """The tools refuse such an address. So an agent has to say that it needs it."""
    [part] = [one for one in catalog.parts if one.name == "from-outside"]
    text = " ".join(part.instructions.split())
    assert "Otherwise name it in your answer and say what it is needed for." in text


def test_whoever_has_a_network_is_told_who_reads_a_source_for_it(
    catalog: Catalog,
) -> None:
    [part] = [one for one in catalog.parts if one.name == "researcher"]
    assert "spawn a researcher and name the link" in " ".join(part.instructions.split())
    researcher = catalog.type("researcher")
    assert researcher is not None
    assert READS_SOURCES <= set(researcher.tools)
    assert catalog.types_with(part) == ["architect", "engineer"]


def test_an_engineer_hands_a_researcher_nothing_else(catalog: Catalog) -> None:
    engineer = catalog.type("engineer")
    assert engineer is not None
    text = " ".join(engineer.instructions.split())
    assert "Spawn a researcher only to have a source from outside read." in text
    # The way that a researcher leads is for questions on the files that it has itself.
    assert catalog.workflows_for(engineer) == ()


def test_whoever_acts_in_the_whole_project_reads_nothing_from_outside(
    catalog: Catalog,
) -> None:
    for kind in (catalog.type("coordinator"), catalog.root):
        assert kind is not None
        assert not OUTSIDE_TOOLS & set(kind.tools), kind.name
