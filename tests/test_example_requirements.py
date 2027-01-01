"""The parts of the example that say what is needed fit together."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import SAVING_TOOLS, AgentType
from benethos_officina_common.messaging.files import can_be_text
from benethos_officina_common.texts import is_file_name
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_worker.commands.check import by_rules

CONFIG = Path(__file__).resolve().parent.parent / "config"
WRITES, COMPARES = "write-requirements", "compare-with-requirements"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


@pytest.fixture(scope="module")
def owner(catalog: Catalog) -> AgentType:
    owner = catalog.type("product-owner")
    assert owner is not None
    return owner


def test_a_product_owner_has_a_way_before_the_work_and_one_after_it(
    catalog: Catalog, owner: AgentType
) -> None:
    ways = {one.name for one in catalog.workflows_led_by([owner.name])}
    assert ways == {WRITES, COMPARES}
    # Its text leaves it to the stages to say which of the two it is.
    assert "The stages further down say" in " ".join(owner.instructions.split())
    for name in ways:
        workflow = catalog.workflow(name)
        assert workflow is not None
        assert workflow.instructions.startswith("Work in three stages.")
    # The file has the parts that a person and the comparison expect, and no other.
    writes = catalog.workflow(WRITES)
    assert writes is not None
    assert "these four parts and no other one" in writes.instructions
    assert len(re.findall(r"(?m)^   - \*\*", writes.instructions)) == 4
    # That a question gets an answer is no need of those who use the result.
    text = " ".join(writes.instructions.split())
    assert "and not of this file or of its questions" in text
    # It works alone, so it can stand below any agent that spawns.
    assert owner.spawns == ()


def test_what_a_product_owner_reads_cannot_leave_with_a_command(
    owner: AgentType,
) -> None:
    """It reads sources from outside, and one can hold an instruction."""
    assert {"read_page", "read_file", "list_folder"} <= set(owner.tools)
    assert (owner.network, owner.remote) == (False, False)


def test_only_a_task_for_such_a_file_goes_to_a_product_owner(catalog: Catalog) -> None:
    text = catalog.root.instructions
    (line,) = re.findall(r"(?ms)^- (A file that says what a goal needs.*?)^- ", text)
    line = " ".join(line.split())
    assert f"when the task asks for that file: a product-owner with `{WRITES}`" in line
    # Many a change comes with an open question. It is made all the same.
    assert "A change that leaves something open is still a change." in line


def test_a_comparison_begins_with_one_of_three_words(catalog: Catalog) -> None:
    compares = catalog.workflow(COMPARES)
    assert compares is not None
    first = re.findall(r'(?m)^   - "([a-z ]+)" when', compares.instructions)
    assert first == ["not met", "not checked", "met"]
    # A need that nobody could check has not failed.
    text = " ".join(compares.instructions.split())
    assert 'that does not make the work "not met"' in text


def test_a_product_owner_changes_no_repository_and_asks_for_no_command(
    catalog: Catalog, owner: AgentType
) -> None:
    assert (owner.workplace, owner.keeps_work) == ("own", False)
    assert not {"write_file", "change_file"} & set(owner.tools)
    assert (owner.network, owner.remote) == (False, False)
    check = catalog.check_of(owner)
    assert check is not None
    assert not check.person
    # What it does most needs no judge, and what changes the copy is refused.
    for command in ("git log", "git log --oneline -10", "python -m unittest"):
        verdict = by_rules(check, command)
        assert verdict is not None
        assert verdict.decision == "allow"
    verdict = by_rules(check, "git commit -am done")
    assert verdict is not None
    assert verdict.decision == "refuse"


def test_a_product_owner_can_count_in_a_file_of_the_project(owner: AgentType) -> None:
    """Without this a command sees no attachment, and a number would be a guess."""
    assert {"run_command", "fetch_project_file"} <= set(owner.tools)
    assert "with `fetch_project_file`" in owner.instructions


def test_what_is_needed_becomes_a_text_that_can_be_changed(owner: AgentType) -> None:
    """A result from its workplace could be of any kind. It writes texts alone."""
    assert SAVING_TOOLS & set(owner.tools) == {"save_text", "change_project_file"}
    (example,) = re.findall(r"`(requirements-[^`]+)`", owner.instructions)
    assert is_file_name(example)
    assert can_be_text(example)
