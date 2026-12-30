"""An agent loads a skill from the server and reads its files."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.tools import skills as tools
from agent_xt_agents.tools.surroundings import Surroundings
from agent_xt_agents.turns.skills import SkillsAtServer, skills_for
from agent_xt_common.messaging.files import FILE_PART
from agent_xt_common.messaging.skills import (
    LoadSkill,
    ReadSkillPart,
    SkillFile,
    SkillInList,
    SkillLoaded,
    SkillPartRead,
)
from agent_xt_common.messaging.tree import NotAllowed

LONG = b"line\n" * (FILE_PART // 5 + 10)


class Server:
    """Has one skill, as the server does."""

    def __init__(self) -> None:
        self.files = {
            "SKILL.md": b"---\nname: letter\n---\nBe kind.",
            "assets/logo.png": b"\x89PNG",
            "references/long.txt": LONG,
        }
        self.asked: list[tuple[str, int]] = []
        self.refuses = False

    async def load_skill(self, request: LoadSkill) -> SkillLoaded | NotAllowed:
        if self.refuses:
            return NotAllowed(reason="There is no such skill.")
        return SkillLoaded(
            instructions="Be kind.",
            compatibility="Needs paper.",
            programs=(),
            python_packages=(),
            files=tuple(
                SkillFile(path=path, size=len(content))
                for path, content in self.files.items()
            ),
        )

    async def read_skill(self, request: ReadSkillPart) -> SkillPartRead | NotAllowed:
        if self.refuses or request.path not in self.files:
            return NotAllowed(reason="There is no such file.")
        self.asked.append((request.path, request.number))
        content = self.files[request.path]
        begin = (request.number - 1) * FILE_PART
        return SkillPartRead(
            file=SkillFile(path=request.path, size=len(content)),
            content=content[begin : begin + FILE_PART],
        )


class Context:
    def __init__(self, skills: SkillsAtServer | None) -> None:
        no_tree: Any = None
        self.deps = Surroundings(Path(), no_tree, skills=skills)


class Told:
    """What a briefing says about skills."""

    turn = 1
    skills = (SkillInList(name="letter", description="Writes a letter."),)


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
def context(server: Server) -> Any:
    told: Any = Told()
    return Context(SkillsAtServer(server, uuid4(), told))


async def test_a_skill_comes_with_its_instructions_and_names_its_files(
    context: Any,
) -> None:
    assert (await tools.load_skill(context, "letter")).split("\n\n") == [
        "These are the instructions of the skill letter.",
        "Be kind.",
        "The skill says where it works: Needs paper.",
        "Its other files, which read_skill_file reads:\n"
        f"- assets/logo.png (4 bytes)\n- references/long.txt ({len(LONG)} bytes)",
    ]


async def test_a_file_of_a_skill_is_read_in_pieces(
    context: Any, server: Server
) -> None:
    path = "references/long.txt"
    first = await tools.read_skill_file(context, "letter", path, most_lines=2)
    assert first.startswith("1\tline\n2\tline\n")
    last = len(LONG) // 5
    text = await tools.read_skill_file(context, "letter", path, first_line=last)
    assert text == f"{last}\tline"
    # The second piece did not fetch the file again.
    assert server.asked == [(path, 1), (path, 2)]
    text = await tools.read_skill_file(context, "letter", "assets/logo.png")
    assert text == "assets/logo.png is no text file. It has 4 bytes."
    with pytest.raises(ToolFailed, match="no line 9"):
        await tools.read_skill_file(context, "letter", "SKILL.md", first_line=9)


async def test_an_agent_hears_what_it_cannot_load(context: Any, server: Server) -> None:
    for name in ("table", "../letter", "x" * 100_000):
        with pytest.raises(ToolFailed, match="that you can use"):
            await tools.load_skill(context, name)
    for path in ("../../secret", "/etc/hosts", "", "a\\b"):
        with pytest.raises(ToolFailed, match="has no file"):
            await tools.read_skill_file(context, "letter", path)
    with pytest.raises(ToolFailed, match="no such file"):
        await tools.read_skill_file(context, "letter", "none.txt")
    server.refuses = True
    with pytest.raises(ToolFailed, match="no such skill"):
        await tools.load_skill(context, "letter")
    nothing: Any = Context(None)
    with pytest.raises(ToolFailed, match="There is no skill"):
        await tools.load_skill(nothing, "letter")


def test_an_agent_without_a_skill_asks_for_none(server: Server) -> None:
    told: Any = Told()
    assert skills_for(told, server, uuid4()) is not None
    told.skills = ()
    assert skills_for(told, server, uuid4()) is None
