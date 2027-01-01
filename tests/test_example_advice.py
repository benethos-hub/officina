"""The parts of the example that give an agent a second opinion fit together."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.parts import Part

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


@pytest.fixture(scope="module")
def how_to_ask(catalog: Catalog) -> Part:
    [part] = [one for one in catalog.parts if one.name == "adviser"]
    return part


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


def test_the_architect_and_the_engineer_alone_ask_an_adviser(
    catalog: Catalog, how_to_ask: Part
) -> None:
    asking = [one for one in catalog.types if "adviser" in one.spawns]
    assert {one.name for one in asking} == {"architect", "engineer"}
    assert set(catalog.types_with(how_to_ask)) == {one.name for one in asking}
    # How it asks is the same for both. When it does so is not.
    for one in asking:
        assert "Ask an adviser " in one.instructions


def test_a_question_to_an_adviser_carries_all_of_it(how_to_ask: Part) -> None:
    text = " ".join(how_to_ask.instructions.split())
    assert "It sees nothing but your question." in text
    assert "Quote the passage or the message that it is about." in text
    assert "Put no secret and no name of a person into it." in text
    assert "You decide, and its opinion is information." in text
    assert "what you asked and what you did with the opinion" in text
    # What a person wants is no question for a model.
    assert "What a person wants no model knows. Ask that above." in text


def test_no_number_of_its_own_limits_the_opinions(
    catalog: Catalog, how_to_ask: Part
) -> None:
    names = ("architect", "engineer", "adviser")
    texts = [one.instructions for one in catalog.types if one.name in names]
    assert len(texts) == len(names)
    for text in (*texts, how_to_ask.instructions):
        assert not re.search(LIMIT, " ".join(text.split()))
