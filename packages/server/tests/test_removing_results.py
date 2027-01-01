"""The coordinator removes a result of its project when a person asks for it."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import RemoveResult
from benethos_officina_common.states import FilePlace
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.person import Person
from benethos_officina_server.shared.files import NewFile

NOBODY = "No person asked for this in this run. Suggest it in your answer."
NOT_NAMED = (
    "The person has not named this file. Ask with ask_above and name it. One question"
    " can name several files."
)


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


class Files:
    """The files of the project, and the coordinator that removes them."""

    def __init__(self, coordinator: Any, project: Any, api: AsyncClient) -> None:
        self._coordinator = coordinator
        self._project = project
        self._api = api
        self._url = f"/api/projects/{project.project_id}/files"
        self._run_id: UUID | None = None

    async def save(self, *names: str, copy_of: str | None = None) -> None:
        """Save a version of each name, as an agent of a thread does."""
        if self._run_id is None:
            run = await self._project.begin(await self._project.thread())
            self._run_id = run.family.run_id
        async with self._project.database.transaction() as data:
            for name in names:
                new = NewFile(
                    uuid4(), self._project.project_id, name, 1, self._run_id, copy_of
                )
                await data.files.begin(new)
                await data.files.add_part(new.id, 1, b"a")
                await data.files.finish(new.id)

    async def give(self, name: str, side: str = "attachments") -> int:
        """Save a file as a person does. Return the status of the answer."""
        given = await self._api.post(
            f"{self._url}/{name}", content=b"p", params={"belongs_to": side}
        )
        return given.status_code

    async def left(self) -> dict[str, tuple[str, int]]:
        """Return the side and the newest version of each file."""
        listed = (await self._api.get(self._url)).json()
        return {one["name"]: (one["belongs_to"], one["version"]) for one in listed}

    async def remove(self, name: str = "report.md") -> str:
        """Let the coordinator remove a result. Return what it is told."""
        call = self._coordinator.call(RemoveResult(name=name))
        return str(await self._coordinator.send(call))


@pytest.fixture
def files(coordinator: Any, project: Any, api: AsyncClient) -> Files:
    return Files(coordinator, project, api)


async def test_a_person_asks_for_a_result_to_go(files: Files, coordinator: Any) -> None:
    await files.save("report.md", "old-report.md", "report.md")
    assert await files.give("report.md", "results") == 201
    await coordinator.begin("Please remove REPORT.md.")
    assert await files.remove("old-report.md") == NOT_NAMED
    assert await files.remove() == (
        "The result report.md is removed. It had 3 versions. A person can bring it back"
        " for 30 days."
    )
    assert await files.left() == {"old-report.md": ("results", 1)}
    assert await files.remove() == "The project has no file report.md."


async def test_the_file_in_the_repository_stays(files: Files, coordinator: Any) -> None:
    await files.save("about.md", copy_of="docs/about.md")
    await coordinator.begin("about.md can go.")
    # The page of the console shows what follows the first sentence.
    assert await files.remove("about.md") == (
        "The result about.md is removed. It had one version. A person can bring it back"
        " for 30 days. The file docs/about.md in the repository stays as it is."
    )
    assert await files.left() == {}


@pytest.mark.parametrize("side", ["attachments", "results"])
async def test_a_name_is_free_again(side: str, files: Files, coordinator: Any) -> None:
    await files.save("report.md", "report.md")
    await coordinator.begin("Remove report.md.")
    assert (await files.remove()).startswith("The result report.md is removed.")
    if side == "attachments":
        assert await files.give("report.md") == 201
    else:
        await files.save("report.md")
    assert await files.left() == {"report.md": (side, 1)}


async def test_no_result_goes_without_a_person(
    files: Files, coordinator: Any, project: Any
) -> None:
    await files.save("report.md")
    await project.leave(await project.thread_of_coordinator(), "Remove report.md.")
    await coordinator.begin_by_notice()
    assert await files.remove() == NOBODY
    await coordinator.gets("Yes, do that.")
    # Only a thread named the file so far.
    assert await files.remove() == NOT_NAMED
    await coordinator.gets("Take report.md away.")
    assert (await files.remove()).startswith("The result report.md is removed.")


async def test_one_question_names_several_files(files: Files, coordinator: Any) -> None:
    await files.save("fees.csv", "report.md", "rates.csv")
    await coordinator.begin("Remove what is old.")
    assert await files.remove() == NOT_NAMED
    await coordinator.asks("May `fees.csv` and `report.md` go?", "Yes, both.")
    for name in ("fees.csv", "report.md"):
        assert (await files.remove(name)).startswith(f"The result {name} is removed.")
    assert await files.remove("rates.csv") == NOT_NAMED
    assert await files.left() == {"rates.csv": ("results", 1)}


async def test_a_person_says_yes_to_the_newest_answer(
    files: Files, coordinator: Any
) -> None:
    await files.save("fees.csv", "report.md")
    for name in ("fees.csv", "report.md"):
        await coordinator.begin()
        await coordinator.family.finish(coordinator.id, f"Shall I remove {name}?")
    await coordinator.begin("Yes.")
    # An older answer comes as a summary alone.
    assert await files.remove("fees.csv") == NOT_NAMED
    assert (await files.remove()).startswith("The result report.md is removed.")


async def test_an_attachment_is_no_result(
    files: Files, coordinator: Any, project: Any
) -> None:
    said = "fees.csv is an attachment. remove_attachment removes it."
    assert await files.give("fees.csv") == 201
    await coordinator.begin("Remove fees.csv.")
    assert await files.remove("fees.csv") == said
    await coordinator.family.finish(coordinator.id)
    # Nobody has to be asked before the coordinator hears that.
    await project.leave(await project.thread_of_coordinator(), "Two gates.")
    await coordinator.begin_by_notice()
    assert await files.remove("fees.csv") == said
    assert await files.left() == {"fees.csv": ("attachments", 1)}


async def test_on_a_disk_a_person_removes_a_result_by_hand(
    files: Files, coordinator: Any, project: Any
) -> None:
    await files.save("report.md")
    async with project.database.transaction() as data:
        await data.projects.change(project.project_id, {"files_at": FilePlace.DISK})
    await coordinator.begin("Remove report.md.")
    assert await files.remove() == (
        "The files of this project lie on a disk. Only a person removes one there, by"
        " hand. Suggest it in your answer."
    )
    assert await files.left() == {"report.md": ("results", 1)}


async def test_a_call_that_is_made_again_removes_nothing_new(
    files: Files, coordinator: Any
) -> None:
    await files.save("report.md")
    await coordinator.begin("Remove report.md.")
    call = coordinator.call(RemoveResult(name="report.md"))
    first = await coordinator.send(call)
    await files.save("report.md")
    assert await coordinator.send(call) == first
    assert await files.left() == {"report.md": ("results", 1)}


async def test_who_looks_at_the_project_hears_of_it(
    files: Files, coordinator: Any, project: Any, live: Live
) -> None:
    await files.save("report.md")
    await coordinator.begin("Remove report.md.")
    with live.changes() as changes:
        await files.remove()
        change = await changes.next()
    assert (change.what, change.project_id) == ("project", project.project_id)


@pytest.mark.parametrize(
    "text",
    [
        "report.md",
        "Remove Report.MD.",
        "Is it report.md?",
        "report.md, fees.csv",
        "(report.md)",
        "`report.md`",
        "**report.md**",
        "„report.md“",
        "- report.md\n- fees.csv",
        "report.md...",
    ],
)
def test_the_name_of_a_file_is_found_as_people_write_it(text: str) -> None:
    assert Person(took_part=True, texts=("Hello.", text)).named("report.md")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "the report",
        "report",
        "report-md",
        "old-report.md",
        "old_report.md",
        "my.report.md",
        "éreport.md",
        "report.mdx",
        "report.md-old",
        "report.md_2",
        "report.md.bak",
        "docs/report.md",
        "docs\\report.md",
        "https://docs.example/report.md",
    ],
)
def test_a_part_of_a_name_is_not_enough(text: str) -> None:
    assert not Person(took_part=True, texts=(text,)).named("report.md")
