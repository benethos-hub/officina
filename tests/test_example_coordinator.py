"""What the coordinator of the example writes itself, and what it leaves to a thread."""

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
    items = re.split(r"\n\s*\n|\n- ", coordinator.instructions)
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


def test_a_task_of_a_thread_names_no_place_for_a_file(coordinator: AgentType) -> None:
    rule = _rule(coordinator, "Write into each task")
    assert (
        "Leave out how the work is done, unless the person said so. The same holds for"
        " the place and the name of a file."
    ) in rule
