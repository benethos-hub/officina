"""The parts of the example that give an agent a second opinion fit together."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_server.domain.catalog import Catalog, read_catalog

CONFIG = Path(__file__).resolve().parent.parent / "config"
PARTS = [
    "What I would do.",
    "Why.",
    "What can go wrong.",
    "How sure I am.",
    "What the question leaves out.",
]
# How a number that limits the opinions would read.
LIMIT = r"\b(at most|no more than|up to) \w+ (opinions?|times)"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


@pytest.fixture(scope="module")
def adviser(catalog: Catalog) -> AgentType:
    adviser = catalog.type("adviser")
    assert adviser is not None
    return adviser


def test_an_adviser_sees_the_question_alone(adviser: AgentType) -> None:
    assert (adviser.tools, adviser.spawns, adviser.skills) == ((), (), ())
    assert (adviser.workplace, adviser.memory) == ("none", "none")
    assert (adviser.network, adviser.remote) == (False, False)
    # A larger model is the whole point of it.
    assert adviser.model == "sonnet"


def test_an_opinion_has_five_parts_in_a_fixed_order(adviser: AgentType) -> None:
    named = re.findall(r"(?m)^\d\. \*\*([^*]+)\*\*", adviser.instructions)
    assert named == PARTS
    # A question back costs two more requests. It assumes and says so.
    text = " ".join(adviser.instructions.split())
    assert "do not ask for it" in text
    assert "only when you cannot tell what the question is" in text


def test_the_architect_and_the_engineer_alone_ask_an_adviser(catalog: Catalog) -> None:
    names = [file.stem for file in (CONFIG / "agent-types").glob("*.md")]
    types = [one for one in map(catalog.type, names) if one is not None]
    assert len(types) == len(names)
    asking = {one.name: one for one in types if "adviser" in one.spawns}
    assert set(asking) == {"architect", "engineer"}
    for one in asking.values():
        text = " ".join(one.instructions.split())
        # The adviser sees the question alone, so the question carries all of it.
        assert "It sees nothing but your question." in text
        assert "Quote the passage or the message that it is about." in text
        assert "Put no secret and no name of a person into it." in text
        assert "You decide, and its opinion is information." in text
        assert "what you asked and what you did with the opinion" in text
        # What a person wants is no question for a model.
        assert "What a person wants no model knows. Ask that above." in text


def test_no_number_of_its_own_limits_the_opinions(catalog: Catalog) -> None:
    for name in ("architect", "engineer", "adviser"):
        one = catalog.type(name)
        assert one is not None
        text = " ".join(one.instructions.split())
        assert not re.search(LIMIT, text)
