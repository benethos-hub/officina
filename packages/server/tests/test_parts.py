"""A shared part goes to the agents that have everything that it names."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.agent_types import AgentType, MemoryReach
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.parts import Part, When, text_for
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from given_runs import Work

BUILDER = AgentType(
    name="builder",
    description="Builds.",
    model="default",
    tools=("read_file", "run_command"),
    spawns=("adviser", "reader"),
    network=True,
    memory="parent",
    instructions="Build it.",
)


def _part(name: str, place: int = 1, **when: Any) -> Part:
    return Part(
        name=name,
        description="x",
        place=place,
        when=When(**when),
        instructions=f"On {name}.",
    )


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """Two parts for the types that run commands. One is about the repository."""
    runs: Any = {"tools": ("run_command",)}
    parts = [_part("copy", 2, **runs, repository=True), _part("commands", 1, **runs)]
    return Catalog(catalog.types, catalog.workflows, catalog.checks, parts)


@pytest.mark.parametrize(
    ("when", "fits"),
    [
        ({}, True),
        ({"tools": ["run_command", "read_file"]}, True),
        ({"tools": ["run_command", "write_file"]}, False),
        ({"without_tools": ["write_file", "search_web"]}, True),
        ({"without_tools": ["write_file", "run_command"]}, False),
        ({"spawns": ["adviser"]}, True),
        ({"spawns": ["adviser", "writer"]}, False),
        ({"network": True}, True),
        ({"network": False}, False),
        ({"remote": False}, True),
        ({"remote": True}, False),
        ({"memory": True}, True),
        ({"memory": False}, False),
        ({"talks_to_person": False}, True),
        ({"talks_to_person": True}, False),
        ({"repository": True}, True),
        ({"repository": False}, False),
        ({"tools": ["run_command"], "network": True, "repository": True}, True),
        ({"tools": ["run_command"], "network": False, "repository": True}, False),
    ],
)
def test_everything_that_a_part_names_has_to_hold(
    when: dict[str, Any], fits: bool
) -> None:
    assert When.model_validate(when).fits(BUILDER, repository=True) is fits


@pytest.mark.parametrize("reach", ["all", "parent", "own", "none"])
def test_an_agent_with_a_memory_has_one_however_far_it_reads(
    reach: MemoryReach,
) -> None:
    kind = BUILDER.model_copy(update={"memory": reach})
    assert When(memory=True).fits(kind, repository=True) is (reach != "none")
    assert When(memory=False).fits(kind, repository=True) is (reach == "none")


def test_an_agent_gets_the_parts_that_fit_it_one_after_the_other() -> None:
    commands = _part("commands", tools=("run_command",))
    web, copy = _part("web", tools=("search_web",)), _part("copy", repository=True)
    parts = [commands, web, copy]
    assert text_for(parts, BUILDER, repository=True) == "On commands.\n\nOn copy."
    assert text_for(parts, BUILDER, repository=False) == "On commands."
    assert text_for([web], BUILDER, repository=True) is None


async def test_an_agent_gets_its_parts_with_each_turn(
    projects: Projects, threads: Threads, work: Work
) -> None:
    for repository, parts in (
        ("Parking", "On commands.\n\nOn copy."),
        (None, "On commands."),
    ):
        project = await projects.enter(
            repository or "reading", makes_repository=repository is not None
        )
        thread = await threads.open(project.id, "Count", None)
        family = await work(await threads.enter(thread.id, "Count.", "engineer"))
        briefing = await family.begin(family.root)
        assert briefing.parts == parts


async def test_the_server_shows_the_parts_with_the_types_that_get_them(
    api: AsyncClient,
) -> None:
    told = (await api.get("/api/config")).json()["parts"]
    both = {"description": "x", "types": ["chat-partner", "engineer"]}
    assert told == [
        both | {"name": "commands", "instructions": "On commands.", "repository": None},
        both | {"name": "copy", "instructions": "On copy.", "repository": True},
    ]
