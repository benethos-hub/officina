"""What persons give a project reaches its agents, and a result comes back.

The server, the worker and the types of the example are real. A stand-in takes the
place of every model. The files are opened in the process of the test.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Generator
from contextlib import AbstractAsyncContextManager
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import openpyxl
import pytest
from PIL import ExifTags, Image

from benethos_officina_worker.files.disk import Disk

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
Call = tuple[str, dict[str, Any]]
Play = Generator[list[Call] | str, str]
MakeCast = Callable[[list[Callable[[str], Play]]], Any]

GOAL = "What do the files show? Write a report."
CLEAR = (
    "I need report.md no more, and rules.md neither. Remove both. Note down for all"
    " that we are open day and night, and that they may read the folder plans."
)
TASK = "Write the report on the sign."
# A PDF that consists of plain characters alone.
FEES = b"""%PDF-1.4
1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj
2 0 obj <</Type/Pages/Kids[3 0 R]/Count 1>> endobj
3 0 obj <</Type/Page/Parent 2 0 R/MediaBox[0 0 99 99]/Contents 5 0 R
/Resources<</Font<</F 4 0 R>>>>>> endobj
4 0 obj <</Type/Font/Subtype/Type1/BaseFont/Helvetica>> endobj
5 0 obj <</Length 32>> stream
BT /F 9 Tf (Three euros) Tj ET
endstream endobj
trailer <</Root 1 0 R>>
startxref
0
%%EOF
"""


def _photo() -> bytes:
    """A photo that is stored on its side, as a camera does it."""
    notes, written = Image.Exif(), BytesIO()
    notes[ExifTags.Base.Orientation] = 6
    Image.new("RGB", (4_032, 3_024), "red").save(written, "JPEG", exif=notes)
    return written.getvalue()


def _table() -> bytes:
    table, written = openpyxl.Workbook(), BytesIO()
    for row in (("day", "cars"), ("Monday", 12)):
        table.active.append(row)
    table.save(written)
    return written.getvalue()


ATTACHMENTS = {
    "sign.jpg": _photo,
    "fees.pdf": lambda: FEES,
    "stays.xlsx": _table,
    "rules.md": lambda: b"Everybody pays.\n",
}


class Yard:
    """The project of the test, used as a person uses it."""

    def __init__(self, api: httpx.AsyncClient, project: str, console: str) -> None:
        self._api = api
        self.id = project
        self.url = f"/api/projects/{project}"
        self._console = f"/api/threads/{console}/runs"

    async def say(self, text: str) -> None:
        answer = await self._api.post(self._console, json={"task": text})
        assert answer.status_code == 201, answer.text

    async def runs(self) -> list[dict[str, Any]]:
        """The runs of the console."""
        return list((await self._api.get(self._console)).json())

    async def answer(self, text: str) -> None:
        """Answer the question of the coordinator once there is one."""
        async with asyncio.timeout(30):
            while not (waiting := (await self._api.get("/api/waiting")).json()):
                await asyncio.sleep(0.05)
        (asks,) = waiting
        url = f"/api/agents/{asks['agent_id']}/answer"
        answer = await self._api.post(url, json={"answer": text})
        assert answer.is_success, answer.text

    async def rests(self, runs: int) -> None:
        """Wait until so many runs were entered and all have finished."""
        async with asyncio.timeout(30):
            while True:
                states = [one["state"] for one in (await self._get("/api/runs"))]
                if len(states) == runs and set(states) == {"finished"}:
                    return
                assert not {"failed", "stopped"} & set(states)
                await asyncio.sleep(0.05)

    async def files(self) -> dict[str, tuple[str, int]]:
        """Return the side and the newest version of each file."""
        listed = await self._get(f"{self.url}/files")
        return {one["name"]: (one["belongs_to"], one["version"]) for one in listed}

    async def folders(self) -> list[str]:
        return list((await self._get(self.url))["folders"])

    async def _get(self, path: str) -> Any:
        return (await self._api.get(path)).json()


@pytest.fixture
def config_folder() -> Path:
    """The example of the repository, in place of the types for tests."""
    return Path(__file__).resolve().parents[3] / "config"


class Team:
    """What the coordinator and the agents of its thread do, and what they heard."""

    def __init__(self) -> None:
        self.told: dict[str, str] = {}
        self.read: list[str] = []
        self.refused: list[str] = []

    def looks(self, told: str) -> Play:
        self.told["coordinator"] = told
        yield [("list_project_files", {})]
        names = ("sign.jpg", "fees.pdf", "stays.xlsx")
        self.read.append((yield [("read_project_file", {"name": n}) for n in names]))
        question = {"question": "Which sign counts?", "tried": "I looked at it."}
        answer = yield [("ask_above", question)]
        assert "The red one." in answer
        yield [("open_thread", {"title": "Report", "task": TASK})]
        yield [("end_run", {"answer": "It is on its way.", "summary": "A report."})]

    def hands_on(self, told: str) -> Play:
        self.told["dispatcher"] = told
        task = "Read sign.jpg and rules.md and write report.md."
        yield [("spawn_agent", {"type": "researcher", "task": task})]
        yield "The report is in report.md."

    def writes(self, told: str) -> Play:
        self.told["researcher"] = told
        names = ("sign.jpg", "rules.md")
        self.read.append((yield [("read_project_file", {"name": n}) for n in names]))
        # No agent of a thread changes what a person gave.
        changed = {"name": "rules.md", "text": "Nobody pays."}
        self.refused.append((yield [("save_text", changed)]))
        yield [("save_text", {"name": "report.md", "text": "The sign is red."})]
        yield "Written."

    def corrects(self, told: str) -> Play:
        self.told["notice"] = told
        self.read.append((yield [("read_project_file", {"name": "report.md"})]))
        change = {"passage": "red", "new": "red and large"}
        yield [("change_project_file", {"name": "report.md", **change})]
        change = {"name": "rules.md", "passage": "Everybody", "new": "Nobody"}
        self.refused.append((yield [("change_project_file", change)]))
        self.read.append((yield [("list_project_files", {})]))
        yield [("end_run", {"answer": "Here it is.", "summary": "It is there."})]

    def clears(self, told: str) -> Play:
        self.told["removal"] = told
        # The person has named both. Each side has a tool of its own.
        self.refused.append((yield [("remove_result", {"name": "rules.md"})]))
        self.read.append((yield [("remove_result", {"name": "report.md"})]))
        self.read.append((yield [("remove_attachment", {"name": "rules.md"})]))
        hours = {"name": "hours.md", "text": "Open day and nihgt."}
        self.read.append((yield [("save_attachment", hours)]))
        change = {"name": "hours.md", "passage": "nihgt", "new": "night"}
        self.read.append((yield [("change_project_file", change)]))
        self.read.append((yield [("add_folder", {"name": "plans"})]))
        self.read.append((yield [("list_project_files", {})]))
        yield [("end_run", {"answer": "That is done.", "summary": "Cleared."})]


async def _begin(api: httpx.AsyncClient, place: str, files: Path) -> tuple[Path, Yard]:
    """Make the project and give it the attachments. Return its folder and itself."""
    entered = await api.post("/api/projects", json={"name": "fees", "files_at": place})
    project = entered.json()["id"]
    (console,) = (await api.get(f"/api/projects/{project}/threads")).json()
    yard = Yard(api, project, console["id"])
    folder = files / f"fees_{project}"
    folder.mkdir(parents=True)
    for name, content in ATTACHMENTS.items():
        if place == "disk":
            (folder / name).write_bytes(content())
        else:
            saved = await api.post(f"{yard.url}/files/{name}", content=content())
            assert saved.status_code == 201, saved.text
    return folder, yard


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_what_a_person_gives_becomes_a_result(
    place: str,
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    make_cast: MakeCast,
    opened_here: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("benethos_officina_worker.turns.turn.sees", lambda model: True)
    folder, yard = await _begin(api, place, tmp_path / "files")
    team = Team()
    cast = make_cast([team.looks, team.corrects, team.clears])
    cast.plays = {TASK: team.hands_on, "write report.md.": team.writes}
    disk = Disk(tmp_path / "files")
    async with run_worker(cast, tmp_path, containers=opened_here, disk=disk):
        await yard.say(GOAL)
        await yard.answer("The red one.")
        await yard.rests(3)
        kept, (first, second) = await yard.files(), await yard.runs()
        await yard.say(CLEAR)
        await yard.rests(4)

    _heard_and_seen(team, cast)
    report, listed = team.read[2:4]
    assert "It is at rest. Run 1 has finished" in team.told["notice"]
    assert "1\tThe sign is red." in report
    given, saved_by_agents = listed.split("Results, which agents saved:")
    assert "rules.md (version 1" in given
    assert "report.md (version 2" in saved_by_agents
    assert "by the coordinator)" in saved_by_agents
    if place == "server":
        by_thread, by_notice, wrong_tool = team.refused
        assert "Only the coordinator changes one" in by_thread
        assert "No person asked for this in this run." in by_notice
        assert wrong_tool == "rules.md is an attachment. remove_attachment removes it."
        assert kept == {
            "fees.pdf": ("attachments", 1),
            "report.md": ("results", 2),
            "rules.md": ("attachments", 1),
            "sign.jpg": ("attachments", 1),
            "stays.xlsx": ("attachments", 1),
        }
    else:
        assert (folder / "rules.md").read_bytes() == ATTACHMENTS["rules.md"]()
        assert kept == {"report.md": ("results", 2)}
    # The page shows a card for what the thread saved and for what was changed.
    assert (first["files"], len(first["notices"])) == ([], 0)
    (notice,) = second["notices"]
    assert [(one["name"], one["version"]) for one in notice["files"]] == [
        ("report.md", 1)
    ]
    assert [(one["name"], one["version"]) for one in second["files"]] == [
        ("report.md", 2)
    ]
    await _done_as_asked(place, team, yard, kept)
    assert (folder / "rules.md").exists() == (place == "disk")


def _heard_and_seen(team: Team, cast: Any) -> None:
    # Everybody heard of the files with the first message. The first of the thread opens
    # none and hands the names on.
    for who in ("coordinator", "dispatcher", "researcher"):
        for name in ATTACHMENTS:
            assert f"{name} (" in team.told[who], who
    assert "You cannot open the files yourself." in team.told["dispatcher"]
    assert "Read a file with read_project_file." in team.told["researcher"]
    by_coordinator, by_researcher = team.read[:2]
    # The photo stands upright, and it was made smaller.
    about = "sign.jpg, version 1, is a picture of 3024 x 4032 pixels. It was turned"
    for read in (by_coordinator, by_researcher):
        assert about in read
        assert "You get it with 1659 x 2212 pixels." in read
    assert "Three euros" in by_coordinator
    assert "A: Monday | B: 12" in by_coordinator
    assert "1\tEverybody pays." in by_researcher
    # The coordinator saw the photo again in the turn after the answer.
    assert cast.pictures[:4] == [0, 0, 1, 1]


async def _done_as_asked(
    place: str, team: Team, yard: Yard, kept: dict[str, tuple[str, int]]
) -> None:
    """Check what the coordinator changed when the person asked for it."""
    gone, given_away, noted, changed, folder_added, left = team.read[4:]
    assert folder_added.startswith("The folder plans is added.")
    assert (await yard.folders()) == ["plans"]
    if place == "server":
        back = "A person can bring it back for 30 days."
        assert gone == f"The result report.md is removed. It had 2 versions. {back}"
        said = f"The attachment rules.md is removed. It had one version. {back}"
        assert given_away == said
        assert noted.endswith("as version 1.")
        assert changed.endswith("as version 2.")
        assert "Results" not in left
        assert "hours.md (version 2" in left
        assert "by the coordinator)" in left
        del kept["report.md"], kept["rules.md"]
        kept["hours.md"] = ("attachments", 2)
    else:
        for refusal in (gone, given_away):
            assert "Only a person removes one there" in refusal
        assert "Only a person puts an attachment there" in noted
        assert "has no file hours.md" in changed
        assert "report.md (version 2" in left
    assert await yard.files() == kept
