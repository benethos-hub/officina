"""Agents of the example work with the files of a project, from paper to result.

The server, the worker, the check and the containers are real. A stand-in takes
the place of every model and of the page behind the link.
"""

from __future__ import annotations

import asyncio
import subprocess
import zipfile
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.files.disk import Disk
from benethos_officina_worker.shared.containers import Containers
from benethos_officina_worker.web.pages import Page

pytestmark = pytest.mark.example_config

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
Call = tuple[str, dict[str, str]]

LINK = {"name": "rules", "address": "https://rules.example/parking"}
PROGRAM = """
import csv
from openpyxl import Workbook
from PIL import Image

table = Workbook()
for row in csv.reader(open("../temp/fees.csv")):
    table.active.append(row)
table.save("../temp/fees.xlsx")
Image.new("RGB", (4032, 3024), "red").save("../temp/sign.png")
"""
# What each agent does. In the place of ``None`` it says that it is done.
ENGINEER: list[Call | None] = [
    ("list_project_files", {}),
    ("fetch_project_file", {"name": "fees.csv"}),
    ("read_file", {"path": "2027.txt", "place": "plans"}),
    ("write_file", {"path": "make.py", "text": PROGRAM, "place": "temp"}),
    ("run_command", {"command": "python ../temp/make.py"}),
    ("save_result", {"path": "fees.xlsx", "place": "temp"}),
    ("save_result", {"path": "sign.png", "place": "temp"}),
    ("read_project_file", {"name": "fees.xlsx"}),
    ("run_command", {"command": "head -c 11000000 /dev/zero > scan.bin"}),
    ("write_file", {"path": "notes.md", "text": "How it was made."}),
    ("save_result", {"path": "notes.md"}),
    None,
    ("save_result", {"path": "scan.bin"}),
]
MAKE = "python ../skills/word-document/scripts/make_document.py"
WRITER: list[Call | None] = [
    ("load_skill", {"name": "word-document"}),
    ("write_file", {"path": "page.md", "text": "# Fees\n\nTwo.", "place": "temp"}),
    ("run_command", {"command": f"{MAKE} ../temp/page.md ../temp/page.docx"}),
    ("save_result", {"path": "page.docx", "place": "temp"}),
    ("write_file", {"path": "notes.md", "text": "How it was made."}),
]
COUNT = """
from openpyxl import load_workbook

_, *rows = load_workbook("../temp/fees.xlsx").active.values
print("together", sum(int(euros) for _, euros in rows))
"""
RESEARCHER: list[Call | None] = [
    ("read_page", {"address": "rules"}),
    ("read_project_file", {"name": "fees.xlsx"}),
    ("read_project_file", {"name": "sign.png"}),
    ("fetch_project_file", {"name": "fees.xlsx"}),
    ("write_in_temp", {"path": "count.py", "text": COUNT}),
    ("run_command", {"command": "python ../temp/count.py"}),
    ("run_command", {"command": "git log --reverse --format=%s -- notes.md"}),
    ("list_project_files", {}),
    ("save_text", {"name": "report.md", "text": "The fees follow the rules."}),
]


class Team:
    """Stands in for the model of each agent and for the judge."""

    def __init__(self, engineer: list[Call | None] = ENGINEER) -> None:
        self._engineer = engineer
        # What the calls gave back.
        self.said: list[str] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if info.output_tools:
            verdict = {"reason": "So.", "verdict": "allow"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
        self.said += [
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        ]
        tools = {tool.name for tool in info.function_tools}
        play = self._engineer if "save_result" in tools else RESEARCHER
        number = sum(isinstance(one, ModelResponse) for one in messages)
        call = play[number] if number < len(play) else None
        if call is None:
            return ModelResponse([TextPart(f"Done after {number} answers.")])
        return ModelResponse([ToolCallPart(*call)])


@pytest.fixture
def folders(tmp_path: Path) -> Path:
    for name in ("workdir", "repositories", "copies", "files", "folders/plans"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "folders" / "plans" / "2027.txt").write_text("Four euros.")
    return tmp_path


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_a_paper_becomes_a_result_that_a_person_takes_out(
    place: str,
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    containers: Containers,
    folders: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fetch(address: str, *, inside: bool = False) -> Page:
        assert (address, inside) == (LINK["address"], False)
        return Page(address, ["Everybody pays."])

    monkeypatch.setattr("benethos_officina_worker.turns.web.fetch", fetch)
    monkeypatch.setattr("benethos_officina_worker.turns.turn.sees", lambda model: True)
    line = await open_line(
        name="fees",
        makes_repository=True,
        files_at=place,
        folders=["plans"],
        links=[LINK],
    )
    project = (await api.get("/api/projects")).json()[0]
    url = f"/api/projects/{project['id']}/files"
    paper = b"hours,euros\n1,3\n2,6\n"
    if place == "server":
        await api.post(f"{url}/fees.csv", content=paper)
    else:
        on_disk = folders / "files" / f"fees_{project['id']}"
        on_disk.mkdir()
        (on_disk / "fees.csv").write_bytes(paper)

    team = Team()
    await line.enter("Make a table.", "engineer")
    await line.enter("Compare the fees with the rules.", "researcher")
    async with run_worker(
        team,
        folders / "workdir",
        folders / "copies",
        containers,
        repositories=folders / "repositories",
        disk=Disk(folders / "files"),
        folders=folders / "folders",
    ):
        assert await line.ended() == ["finished", "finished"], team.said

    first, second = await line.runs()
    # The table and the picture lay beside the copy, and no commit takes the last one.
    assert [(one["name"], one["copy_of"]) for one in first["files"]] == [
        ("fees.xlsx", None),
        ("sign.png", None),
        ("notes.md", "notes.md"),
        ("scan.bin", None),
    ]
    assert [one["name"] for one in second["files"]] == ["report.md"]
    assert "saved 20" in team.said[0]
    assert "by a person" in team.said[0]
    assert "1\tFour euros." in team.said
    # The second counted in the table with a script. It looked into the history of its
    # copy, and that copy leaves no branch.
    assert [one for one in team.said if "together 9" in one]
    assert [one for one in team.said if "Keep what the agent did not commit" in one]
    assert second["branch"] is None
    # Both got the text of the table.
    assert sum("3\trow 2 | A: 1 | B: 3" in one for one in team.said) == 2
    (shown,) = [one for one in team.said if "BinaryImage" in one]
    assert "sign.png, version 1, is a picture of 4032 x 3024 pixels." in shown
    assert "You get it with 2212 x 1659 pixels." in shown
    assert any("Everybody pays." in one for one in team.said)
    listed = team.said[-2]
    assert "fees.xlsx (version 1" in listed
    assert "by the thread Count" in listed
    assert "a copy of notes.md in the repository" in listed

    # It was reminded of the file that no commit takes, and saved it then.
    (reminded,) = [
        one["data"]["text"]["text"]
        for one in await line.events(0)
        if one["kind"] == "agent_reminded"
    ]
    assert "- working-copy: scan.bin, too large for a commit" in reminded
    assert "temp:" not in reminded
    assert _committed(folders, first["commit"]) == ["notes.md"]

    # A person takes the table out. It is one that an office program opens.
    if place == "server":
        table = (await api.get(f"{url}/fees.xlsx/content")).content
    else:
        table = (on_disk / "fees.xlsx").read_bytes()
    with zipfile.ZipFile(BytesIO(table)) as opened:
        assert b"euros" in opened.read("xl/worksheets/sheet1.xml")


async def test_the_skill_of_the_example_makes_a_word_document(
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    containers: Containers,
    folders: Path,
) -> None:
    line = await open_line(name="fees", makes_repository=True)
    project = (await api.get("/api/projects")).json()[0]
    team = Team(WRITER)
    await line.enter("Make a page.", "engineer")
    async with run_worker(
        team,
        folders / "workdir",
        folders / "copies",
        containers,
        repositories=folders / "repositories",
    ):
        assert await line.ended() == ["finished"], team.said
    (run,) = await line.runs()
    assert [one["name"] for one in run["files"]] == ["page.docx"], team.said
    assert any("Headings: 1" in one for one in team.said)
    # Nothing of the skill is in the branch.
    assert _committed(folders, run["commit"]) == ["notes.md"]
    (load,) = [
        one["data"] for one in await line.events(0) if one["kind"] == "skill_load_ended"
    ]
    assert (load["skill"], load["loaded"]) == ("word-document", True)
    assert load["missing"] == {"programs": [], "python_packages": []}
    url = f"/api/projects/{project['id']}/files/page.docx/content"
    with zipfile.ZipFile(BytesIO((await api.get(url)).content)) as opened:
        assert b"Two." in opened.read("word/document.xml")


def _committed(folders: Path, commit: str) -> list[str]:
    (repository,) = (folders / "repositories").iterdir()
    names = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", commit],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )
    return names.stdout.split()
