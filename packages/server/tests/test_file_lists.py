"""A person reads the files of one side of a project in pages."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.files import (
    FILE_PART,
    FileSaved,
    PartKept,
    ReportFile,
    SavePart,
)
from benethos_officina_common.states import FileOrder, FilePlace
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.file_lists import WantedFiles, choose
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.shared.files import StoredFile
from given_messages import given

Work = Callable[[UUID], Awaitable[Any]]
Page = Callable[..., Awaitable[dict[str, Any]]]
NOTHING = {"picture": 0, "document": 0, "table": 0, "text": 0, "other": 0}
# In the order in which a person saves them.
NAMES = ("fees_2026.csv", "Yard.PNG", "offer.docx", "fees-old.csv", "notes.md", "a.zip")


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """The same types. The first agent of a run saves files."""
    helper = catalog.type("helper")
    assert helper is not None
    root = catalog.root.model_copy(update={"tools": ("save_text",)})
    return Catalog([root, helper])


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking")


@pytest.fixture
def page(api: AsyncClient, project: Project) -> Page:
    async def page(side: str = "attachments", **query: Any) -> dict[str, Any]:
        answer = await api.get(f"/api/projects/{project.id}/{side}", params=query)
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    return page


def _names(page: dict[str, Any]) -> list[str]:
    return [one["name"] for one in page["files"]]


async def _in_steps(page: Page, **query: Any) -> list[str]:
    """Read one page behind the other, as a person does."""
    names: list[str] = []
    while True:
        part = await page(skip=len(names), most=4, **query)
        names += _names(part)
        if not part["more"]:
            return names


async def test_a_person_finds_an_attachment(
    files: Files, project: Project, page: Page
) -> None:
    for name in NAMES:
        await files.save(project.id, name, b"1")
    counts = {"picture": 1, "document": 1, "table": 2, "text": 1, "other": 1}
    whole = await page()
    assert _names(whole) == list(reversed(NAMES))
    assert (whole["more"], whole["total"], whole["by_group"]) == (False, 6, counts)
    by_name = ["a.zip", "fees-old.csv", "fees_2026.csv", "notes.md", "offer.docx"]
    by_name.append("Yard.PNG")
    assert await _in_steps(page, order="name") == by_name
    assert await _in_steps(page) == list(reversed(NAMES))
    # The group does not count under itself, and the total under nothing.
    tables = await page(group="table")
    assert _names(tables) == ["fees-old.csv", "fees_2026.csv"]
    assert (tables["total"], tables["by_group"]) == (6, counts)
    # All words count, in any order, and a sign is only itself.
    for text, names in (
        ("CSV fees", ["fees-old.csv", "fees_2026.csv"]),
        ("fees gone", []),
        ("_", ["fees_2026.csv"]),
        ("%", []),
        ("  ", list(reversed(NAMES))),
    ):
        assert _names(await page(text=text)) == names
    fees = await page(text="s", group="table", order="name", most=1)
    assert (_names(fees), fees["more"]) == (["fees-old.csv"], True)
    assert fees["by_group"] == NOTHING | {"table": 2, "text": 1}
    behind = await page(skip=6)
    assert (behind["files"], behind["more"], behind["total"]) == ([], False, 6)
    # A new version brings a file to the front and is listed alone.
    await files.save(project.id, "offer.docx", b"22")
    (first, *_), total = (whole := await page())["files"], whole["total"]
    assert (first["name"], first["version"], first["size"]) == ("offer.docx", 2, 2)
    assert total == 6


@pytest.mark.parametrize("place", FilePlace)
async def test_a_result_is_found_by_the_title_of_its_thread(
    place: FilePlace,
    files: Files,
    agent_files: AgentFiles,
    project: Project,
    projects: Projects,
    threads: Threads,
    work: Work,
    page: Page,
) -> None:
    await projects.change(project.id, files_at=place)
    if place == FilePlace.SERVER:
        await files.save(project.id, "car-park.md", b"1")
    for title, name in (("Car park", "report.md"), ("Fees", "table.csv")):
        thread = await threads.open(project.id, title, None)
        agent_id = (await work(await threads.enter(thread.id, "a"))).root
        about: dict[str, Any] = {"agent_id": agent_id, "turn": 1, "name": name}
        saved = (
            await agent_files.save_part(
                given(
                    SavePart, **about, size=1, file_id=uuid4(), number=1, content=b"1"
                )
            )
            if place == FilePlace.SERVER
            else await agent_files.report_file(ReportFile(**about, size=1, version=1))
        )
        assert saved == FileSaved(version=1)
    if place == FilePlace.SERVER:
        # The last part of this one is missing.
        begun = given(
            SavePart,
            agent_id=agent_id,
            turn=1,
            name="car-half.md",
            size=FILE_PART + 1,
            file_id=uuid4(),
            number=1,
            content=b"a" * FILE_PART,
        )
        assert await agent_files.save_part(begun) == PartKept()
    assert _names(await page("results")) == ["table.csv", "report.md"]
    # One word stands in the title and the other one in the name.
    found = await page("results", text="park REPORT")
    assert (_names(found), found["total"]) == (["report.md"], 2)
    assert found["by_group"] == NOTHING | {"text": 1}
    listed = ["car-park.md"] if place == FilePlace.SERVER else []
    assert _names(await page(text="car")) == listed


async def test_a_page_of_files_can_be_empty_or_refused(
    api: AsyncClient, project: Project, page: Page
) -> None:
    for side in ("attachments", "results"):
        empty = {"files": [], "more": False, "total": 0, "by_group": NOTHING}
        assert await page(side) == empty
        assert (await api.get(f"/api/projects/{uuid4()}/{side}")).status_code == 404
        for wrong in (
            {"text": "a" * 201},
            {"group": "film"},
            {"order": "size"},
            {"skip": -1},
            {"most": 0},
            {"most": 101},
        ):
            url = f"/api/projects/{project.id}/{side}"
            assert (await api.get(url, params=wrong)).status_code == 422


def test_files_that_were_saved_at_the_same_moment_keep_their_order() -> None:
    now = datetime(2026, 12, 30, tzinfo=UTC)

    def file(name: str, saved_at: datetime) -> StoredFile:
        return StoredFile(
            id=uuid4(),
            project_id=uuid4(),
            name=name,
            size=1,
            run_id=None,
            version=1,
            saved_at=saved_at,
            thread_id=None,
            thread=None,
            place=None,
            by_coordinator=False,
        )

    names = ("b.md", "C.md", "a.md", "B.md")
    files = [file("z.md", now + timedelta(seconds=1)), *(file(n, now) for n in names)]
    for in_some_order in (files, files[::-1]):
        for order, expected in (
            (FileOrder.NEWEST, ["z.md", "a.md", "B.md", "b.md", "C.md"]),
            (FileOrder.NAME, ["a.md", "B.md", "b.md", "C.md", "z.md"]),
        ):
            wanted = WantedFiles(order=order)
            pages = [choose(in_some_order, wanted, skip=n, most=2) for n in (0, 2, 4)]
            assert [one.name for page in pages for one in page.files] == expected
            assert [page.more for page in pages] == [True, True, False]
