"""What the coordinator of the example does by itself, and what it does not."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_server.domain.catalog import read_catalog

CONFIG = Path(__file__).resolve().parent.parent / "config"
# What somebody has to think through, by the words of the text.
THOUGHT_THROUGH = ["requirements", "design", "architecture", "plan", "concept"]


@pytest.fixture(scope="module")
def coordinator() -> AgentType:
    coordinator = read_catalog(CONFIG).type("coordinator")
    assert coordinator is not None
    return coordinator


def _rule(coordinator: AgentType, begin: str) -> str:
    """Return the item of a list that begins with these words, in one line."""
    items = re.split(r"\n\s*\n(?:- )?|\n- ", coordinator.instructions)
    (rule,) = (" ".join(one.split()) for one in items if one.startswith(begin))
    return rule


def test_a_thread_writes_what_has_to_be_thought_through(
    coordinator: AgentType,
) -> None:
    rule = _rule(coordinator, "Have a thread write")
    first = rule.split(". ")[0]
    assert re.findall("|".join(THOUGHT_THROUGH), first) == THOUGHT_THROUGH
    # A person asks for one in a few words, and it can begin small.
    assert "also when the person asks you for it in one sentence" in rule
    assert "also when it would be short" in rule


def test_a_coordinator_writes_a_few_lines_alone(coordinator: AgentType) -> None:
    rule = _rule(coordinator, "A file that you write yourself")
    assert "has a few lines at most" in rule
    # A model reads an example as a permission. So none of these words stands here, and
    # neither does "list", since requirements are one too.
    for word in (*THOUGHT_THROUGH, "list", "document", "report"):
        assert word not in rule
    # Nothing else that it has saves such a file as a result.
    assert "save_text" in coordinator.tools


def test_a_source_that_a_person_named_is_entered_without_asking(
    coordinator: AgentType,
) -> None:
    about = _rule(coordinator, "A link leads to a source")
    assert "such as a page or a public Git repository" in about
    assert "also the files of a repository" in about
    named = _rule(coordinator, "When the person wrote the address")
    assert "in their own text and the work needs it" in named
    assert "add a link to it without asking first" in named
    other = _rule(coordinator, "Every other source")
    assert "needs a yes of the person first" in other
    assert "and for one that you know yourself" in other
    # The rule for the settings does not take it back.
    settings = _rule(coordinator, "Change a link or the instructions")
    assert (
        "A new link to a source that the person named is the one exception." in settings
    )


def test_a_task_of_a_thread_names_no_place_for_a_file(coordinator: AgentType) -> None:
    rule = _rule(coordinator, "Write into each task")
    assert (
        "Leave out how the work is done, unless the person said so. The same holds for"
        " the place and the name of a file."
    ) in rule


def test_what_a_person_did_stays_unless_the_person_asks(coordinator: AgentType) -> None:
    rule = _rule(coordinator, "Do not undo what a person did by their own act")
    assert "unless the person asks for it" in rule
    assert "a thread that a person closed without its result" in rule
    # It may open every other closed thread again.
    goes_on = _rule(coordinator, "Look at the threads that there are")
    assert "A closed one is opened again for it" in goes_on
