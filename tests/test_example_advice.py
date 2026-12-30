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
