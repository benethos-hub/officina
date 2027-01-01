"""The parts of the example that answer a question about files fit together."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import (
    CHANGING_TOOLS,
    SAVING_TOOLS,
    AgentType,
)
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_worker.commands.check import by_rules

CONFIG = Path(__file__).resolve().parent.parent / "config"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


@pytest.fixture(scope="module")
def researcher(catalog: Catalog) -> AgentType:
    researcher = catalog.type("researcher")
    assert researcher is not None
    return researcher


@pytest.fixture(scope="module")
def check(catalog: Catalog, researcher: AgentType) -> Check:
    check = catalog.check_of(researcher)
    assert check is not None
    return check


def test_a_researcher_leaves_nothing_in_the_repository(
    researcher: AgentType, check: Check
) -> None:
    assert (researcher.workplace, researcher.keeps_work) == ("own", False)
    assert CHANGING_TOOLS & set(researcher.tools) == {
        "run_command",
        "write_in_temp",
        "fetch_project_file",
    }
    # A file that a program made goes with the copy.
    assert SAVING_TOOLS & set(researcher.tools) == {"save_text"}
    assert (check.name, check.person) == ("reading", False)


def test_what_a_researcher_reads_cannot_leave_with_a_command(
    researcher: AgentType,
) -> None:
    """It reads pages of the web, and a page can hold an instruction."""
    assert "read_page" in researcher.tools
    assert (researcher.network, researcher.remote) == (False, False)


def test_the_dispatcher_sends_a_question_on_the_history_to_a_researcher(
    catalog: Catalog, researcher: AgentType
) -> None:
    dispatcher = catalog.type("dispatcher")
    assert dispatcher is not None
    text = " ".join(dispatcher.instructions.split())
    assert (
        "An answer from the files or from the history of the repository: a researcher"
        " with `question-about-files`." in text
    )
    assert "run_command" in researcher.tools


def test_the_cases_that_a_researcher_answers_alone(
    catalog: Catalog, researcher: AgentType
) -> None:
    way = catalog.workflow("question-about-files")
    assert way is not None
    text = " ".join(way.instructions.split())
    assert "when up to five of them are enough" in text
    assert "when a few commands give you the answer without your reading more" in text
    # One command printed twelve pages, and they counted as read by nobody.
    assert "find those that the question is about and count them" in text
    assert "A command that prints files is reading them." in text
    assert "when it asks about the history of the repository" in text
    assert "The next two stages are for every other question." in text
    # The type says the same cases, so that it does not narrow them to a few files.
    own = " ".join(researcher.instructions.split())
    assert "when you need the text of a few files alone" in own
    assert "when a few commands give you the answer" in own
    assert "when the question is about the history of the repository" in own


def test_the_commands_that_a_researcher_is_told_of_pass_by_a_rule(
    researcher: AgentType, check: Check
) -> None:
    named = re.findall(r"`(git [a-z]+)`", researcher.instructions)
    assert named == ["git log", "git show", "git blame"]
    for command in named:
        ruled = by_rules(check, f"{command} -5 README.md")
        assert ruled is not None, command
        assert ruled.decision == "allow"


def test_the_judge_knows_the_scripts_of_a_researcher(check: Check) -> None:
    text = " ".join(check.instructions.split())
    assert "A script below `../temp` that only tries something out" in text
