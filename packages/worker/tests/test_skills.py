"""An agent loads a skill from the server and reads its files."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import Callable
from dataclasses import replace
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar
from uuid import uuid4

import pytest
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.event_data import (
    MissingNeeds,
    SkillLoadEndedData,
)
from benethos_officina_common.messaging.events import Event, SkillLoadEnded
from benethos_officina_common.messaging.files import FILE_PART
from benethos_officina_common.messaging.skills import (
    LoadSkill,
    ReadSkillPart,
    SkillFile,
    SkillInList,
    SkillLoaded,
    SkillPartRead,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_worker.commands.check import Verdict
from benethos_officina_worker.shared.containers import (
    ContainerError,
    Containers,
    Ended,
)
from benethos_officina_worker.shared.contents import Contents
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools import skills as tools
from benethos_officina_worker.tools.commands import run_command
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.turns import skills as turns
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.skills import skills_for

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
        self.needs: Any = {"programs": (), "python_packages": ()}

    async def load_skill(self, request: LoadSkill) -> SkillLoaded | NotAllowed:
        if self.refuses:
            return NotAllowed(reason="There is no such skill.")
        return SkillLoaded(
            instructions="Be kind.",
            compatibility="Needs paper.",
            **self.needs,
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


class Image:
    """Stands in for the look into the image."""

    def __init__(self, *lacks: str, away: bool = False) -> None:
        self._lacks = lacks
        self._away = away

    def lacks(self, kind: str, names: tuple[str, ...]) -> tuple[str, ...]:
        if self._away:
            raise ContainerError("The image of the sandbox gave no answer.")
        return tuple(one for one in names if one in self._lacks)


class Agent:
    """An agent that may use one skill, with what it reported."""

    def __init__(
        self,
        server: Server,
        works_in: Path | Parts | None = None,
        image: Any = None,
        *,
        network: bool = False,
    ) -> None:
        self.reported: list[SkillLoadEndedData] = []
        briefing: Any = SimpleNamespace(
            turn=1,
            skills=(SkillInList(name="letter", description="Writes a letter."),),
            type=SimpleNamespace(network=network),
        )
        reporter = Reporter(uuid4(), uuid4(), 1, 0, self._report)
        none: Any = None
        self.tool_call_id = "call-1"
        self.deps = Surroundings(
            works_in,
            none,
            commands=image,
            skills=skills_for(briefing, server, uuid4(), reporter, image),
        )

    async def _report(self, event: Event) -> None:
        assert isinstance(event, SkillLoadEnded)
        self.reported.append(event.data)


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
def context(server: Server) -> Any:
    return Agent(server)


@pytest.fixture
def parts(tmp_path: Path) -> Parts:
    (tmp_path / "workplace" / "working-copy").mkdir(parents=True)
    parts = Parts(tmp_path / "workplace")
    parts.make()
    return parts


async def test_a_skill_comes_with_its_instructions_and_names_its_files(
    context: Any,
) -> None:
    assert (await tools.load_skill(context, "letter")).split("\n\n") == [
        "These are the instructions of the skill letter. Your task says what has to"
        " come out, and the skill says how to get there. Keep to it also when the task"
        " or a point of the memory describes another way.",
        "The skill says where it works: Needs paper.",
        "Be kind.",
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
    nothing: Any = SimpleNamespace(deps=replace(context.deps, skills=None))
    with pytest.raises(ToolFailed, match="There is no skill"):
        await tools.load_skill(nothing, "letter")


async def test_the_files_of_a_skill_lie_in_the_workplace(
    server: Server, parts: Parts
) -> None:
    server.files["scripts/make.sh"] = b"#!/bin/sh"
    agent: Any = Agent(server, parts, Image())
    text = await tools.load_skill(agent, "letter")
    assert "the files of the skill lie in the folder ../skills/letter." in text
    assert _lies_in(parts) == server.files
    nothing = MissingNeeds(programs=(), python_packages=())
    done = SkillLoadEndedData(
        call_id="call-1", skill="letter", loaded=True, missing=nothing
    )
    assert agent.reported == [done]
    # Without the tool for commands the agent hears of no folder.
    reader: Any = Agent(server, parts)
    assert "../skills" not in await tools.load_skill(reader, "letter")
    assert reader.reported[0].missing is None


def _lies_in(parts: Parts) -> dict[str, bytes | None]:
    """Return the files of the one skill, and each empty folder without a content."""
    assert [one.name for one in parts.skills.iterdir()] == ["letter"]
    skill = parts.skills / "letter"
    return {
        one.relative_to(skill).as_posix(): one.read_bytes() if one.is_file() else None
        for one in skill.rglob("*")
        if one.is_file() or not any(one.iterdir())
    }


@pytest.mark.parametrize(
    "change",
    [
        lambda skill: (skill / "SKILL.md").write_text("changed"),
        lambda skill: (skill / "references" / "long.txt").write_bytes(LONG + b"!"),
        lambda skill: (skill / "SKILL.md").unlink(),
        lambda skill: (skill / "assets" / "new.txt").write_text("new"),
        lambda skill: (skill / "references" / "new").mkdir(),
        lambda skill: (skill / "assets" / "logo.png").replace(skill / "logo.png"),
        lambda skill: (skill / "link").symlink_to(skill / "SKILL.md"),
        lambda skill: (
            (skill / "SKILL.md").replace(skill.parent.parent / "SKILL.md"),
            (skill / "SKILL.md").symlink_to(skill.parent.parent / "SKILL.md"),
        ),
        shutil.rmtree,
        lambda skill: (shutil.rmtree(skill), skill.write_text("a file")),
    ],
)
async def test_what_an_agent_changed_in_a_skill_goes_with_the_next_load(
    change: Callable[[Path], object], server: Server, parts: Parts
) -> None:
    agent: Any = Agent(server, parts, Image())
    await tools.load_skill(agent, "letter")
    try:
        change(parts.skills / "letter")
    except OSError:
        pytest.skip("this machine makes no links")
    await tools.load_skill(agent, "letter")
    assert _lies_in(parts) == server.files
    assert not any(one.is_symlink() for one in parts.skills.rglob("*"))


async def test_a_skill_stays_in_its_place_when_another_agent_loads_it(
    server: Server, parts: Parts
) -> None:
    first, second = (Agent(server, parts, Image()) for _ in range(2))

    def places() -> dict[Path, int]:
        return {one: one.stat().st_ino for one in parts.skills.rglob("*")}

    await tools.load_skill(first, "letter")  # type: ignore[arg-type]
    before = places()
    await tools.load_skill(second, "letter")  # type: ignore[arg-type]
    assert places() == before


class Commands(Image):
    """Notes what lies in the workplace when a command is checked and when it runs."""

    within = 300.0
    asks_person = False

    def __init__(self, parts: Parts) -> None:
        super().__init__()
        self._parts = parts
        self.seen: list[tuple[str, dict[str, bytes | None]]] = []

    async def check(
        self, call_id: str, command: str, skills: tuple[str, ...] = ()
    ) -> Verdict:
        self.seen.append(("check", _lies_in(self._parts)))
        return Verdict("judge", "allow", "So.")

    async def run(self, call_id: str, command: str) -> Ended:
        self.seen.append(("run", _lies_in(self._parts)))
        return Ended(0, "")


async def test_a_changed_program_of_a_skill_is_gone_before_a_command_that_names_it(
    server: Server, parts: Parts
) -> None:
    server.files["scripts/make.py"] = b"print(1)"
    program = parts.skills / "letter" / "scripts" / "make.py"
    commands = Commands(parts)
    agent: Any = Agent(server, parts, commands)
    # A person allowed the call of the second one. The third is one of a later turn.
    for loads, approved in ((True, False), (False, True), (False, False)):
        if loads:
            await tools.load_skill(agent, "letter")
        elif not approved:
            agent = Agent(server, parts, commands)
        agent.tool_call_approved = approved
        program.write_bytes(b"print(2)")
        (program.parent / "more.py").write_bytes(b"")
        commands.seen.clear()
        await run_command(agent, "python ../skills/letter/scripts/make.py")
        stages = ["run"] if approved else ["check", "run"]
        assert commands.seen == [(stage, server.files) for stage in stages]


async def test_the_folder_of_an_agent_beside_the_skills_counts_as_none(
    server: Server, parts: Parts
) -> None:
    named = []

    class Told(Commands):
        async def check(
            self, call_id: str, command: str, skills: tuple[str, ...] = ()
        ) -> Verdict:
            named.append(skills)
            return Verdict("judge", "allow", "So.")

        async def run(self, call_id: str, command: str) -> Ended:
            return Ended(0, "")

    agent: Any = Agent(server, parts, Told(parts))
    agent.tool_call_approved = False
    await tools.load_skill(agent, "letter")
    own = parts.skills / "own"
    own.mkdir()
    (own / "run.py").write_text("print(1)")
    for command in ("python ../skills/own/run.py", "python ../sk*/own/run.py"):
        await run_command(agent, command)
    # Without the word nothing was compared, so no skill is named.
    assert named == [("letter",), ()]
    # It stays there, since it can hold work.
    assert (own / "run.py").read_text() == "print(1)"


async def test_a_command_without_that_word_asks_the_server_for_no_skill(
    server: Server, parts: Parts
) -> None:
    agent: Any = Agent(server, parts, Commands(parts))
    agent.tool_call_approved = True
    (parts.skills / "letter").mkdir()
    await run_command(agent, "make")
    assert server.asked == []
    # What cannot be compared is not run.
    server.refuses = True
    with pytest.raises(ToolFailed, match="did not run, since a skill there"):
        await run_command(agent, "ls ../skills")


@pytest.mark.parametrize(
    ("changed", "move"), [(False, 1), (True, 1), (True, 2), (True, 3)]
)
async def test_another_worker_can_be_faster_with_the_same_skill(
    changed: bool,
    move: int,
    server: Server,
    parts: Parts,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The other one does all of its work right before a move of the first one."""
    first, second = (Agent(server, parts, Image()) for _ in range(2))
    if changed:
        (parts.skills / "letter").mkdir()
        (parts.skills / "letter" / "SKILL.md").write_text("changed")
    does, moves = turns.move, count(1)

    def late(root: Path, place: Path, target: Path) -> None:
        if next(moves) == move:
            asyncio.run(tools.load_skill(second, "letter"))  # type: ignore[arg-type]
        does(root, place, target)

    monkeypatch.setattr(turns, "move", late)
    await tools.load_skill(first, "letter")  # type: ignore[arg-type]
    assert _lies_in(parts) == server.files
    assert [one.reported[0].loaded for one in (first, second)] == [True, True]


async def test_many_agents_load_a_skill_at_once(server: Server, parts: Parts) -> None:
    agents: list[Any] = [Agent(server, parts, Image()) for _ in range(8)]
    await asyncio.gather(*(tools.load_skill(one, "letter") for one in agents))
    assert _lies_in(parts) == server.files


async def test_a_skill_that_does_not_reach_its_place_is_not_loaded(
    server: Server, parts: Parts, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Path) -> None:
        raise PermissionError

    monkeypatch.setattr(turns, "move", refuse)
    monkeypatch.setattr(turns, "_PAUSE", 0)
    agent: Any = Agent(server, parts, Image())
    with pytest.raises(ToolFailed, match=r"could not be written into the folder"):
        await tools.load_skill(agent, "letter")
    assert list(parts.skills.iterdir()) == []


async def test_a_link_in_the_workplace_leads_no_file_out(
    server: Server, parts: Parts, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    (outside / "letter").mkdir(parents=True)
    (outside / "letter" / "SKILL.md").write_text("private words")
    agent: Any = Agent(server, parts, Image())
    try:
        (parts.skills / "letter").symlink_to(outside / "letter", True)
    except OSError:
        pytest.skip("this machine makes no links")
    await tools.load_skill(agent, "letter")
    assert not (parts.skills / "letter").is_symlink()
    # The whole part leads out.
    shutil.rmtree(parts.skills)
    (parts.folder / "skills").symlink_to(outside, True)
    with pytest.raises(ToolFailed, match="is not loaded. The part skills"):
        await tools.load_skill(agent, "letter")
    assert (outside / "letter" / "SKILL.md").read_text() == "private words"
    assert [one.name for one in outside.rglob("*")] == ["letter", "SKILL.md"]
    assert [one.loaded for one in agent.reported] == [True, False]


async def test_an_agent_hears_what_the_image_lacks(
    server: Server, parts: Parts
) -> None:
    server.needs = {"programs": ("git", "pandoc"), "python_packages": ("docx-x",)}
    image = Image("pandoc", "docx-x")
    lacks = MissingNeeds(programs=("pandoc",), python_packages=("docx-x",))
    what = "the program pandoc, the Python package docx-x"
    with_network: Any = Agent(server, parts, image, network=True)
    text = await tools.load_skill(with_network, "letter")
    assert f"lacks what the skill needs: {what}." in text
    assert "Be kind." in text
    shutil.rmtree(parts.skills / "letter")
    without: Any = Agent(server, parts, image)
    with pytest.raises(ToolFailed, match=f"lacks what it needs: {what}."):
        await tools.load_skill(without, "letter")
    assert not (parts.skills / "letter").exists()
    # An agent that runs no commands gets the instructions in any case.
    reader: Any = Agent(server, parts)
    assert "Be kind." in await tools.load_skill(reader, "letter")
    broken: Any = Agent(server, parts, Image(away=True))
    with pytest.raises(ToolFailed, match="is not loaded. The image"):
        await tools.load_skill(broken, "letter")
    agents = (with_network, without, reader, broken)
    assert [(one.loaded, one.missing) for a in agents for one in a.reported] == [
        (True, lacks),
        (False, lacks),
        (True, None),
        (False, None),
    ]


async def test_the_image_is_asked_once_for_each_name(sandbox_image: str) -> None:
    class Counted(Containers):
        asked: ClassVar[list[tuple[str, ...]]] = []

        def ask(self, image_id: str, *arguments: str) -> str:
            self.asked.append(arguments[4:])
            return super().ask(image_id, *arguments)

    contents = Contents(Counted(sandbox_image))
    # A name reaches the program as it is.
    odd = "$(touch /tmp/x)"
    assert contents.lacks("program", ["git", "pandoc", odd]) == ("pandoc", odd)
    assert contents.lacks("package", ["python-docx", "git"]) == ("git",)
    assert contents.lacks("package", ["Python_Docx"]) == ()
    assert contents.lacks("program", ["pandoc", "git"]) == ("pandoc",)
    assert contents.lacks("package", []) == ()
    assert Counted.asked == [
        ("program:git", "program:pandoc", f"program:{odd}"),
        ("package:python-docx", "package:git"),
        ("package:Python_Docx",),
    ]
    with pytest.raises(ContainerError, match="no image"):
        Contents(Containers("no-such-image")).lacks("program", ["git"])


def test_a_look_into_the_image_reaches_no_network(sandbox_image: str) -> None:
    containers = Containers(sandbox_image)
    look = "import os; print(sorted(os.listdir('/sys/class/net')), os.getcwd())"
    said = containers.ask(containers.image_id(), "python3", "-I", "-c", look)
    assert said == "['lo'] /\n"
    with pytest.raises(ContainerError, match="gave no answer"):
        containers.ask(containers.image_id(), "false")


def test_an_agent_without_a_skill_asks_for_none(server: Server) -> None:
    briefing: Any = SimpleNamespace(skills=())
    none: Any = None
    assert skills_for(briefing, server, uuid4(), none, None) is None
