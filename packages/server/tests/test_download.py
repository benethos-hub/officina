"""A person downloads a project as one archive."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta, timezone
from io import BytesIO
from typing import cast
from uuid import UUID, uuid4
from zipfile import BadZipFile, ZipFile

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.files import FILE_PART
from benethos_officina_common.states import FilePlace, PackState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.download import described, pack
from benethos_officina_server.domain.projects.files import Files, UnknownFileError
from benethos_officina_server.domain.projects.files_in_archive import EveryFile
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.shared import times
from benethos_officina_server.shared.archives import PartOfArchive, TextFile
from benethos_officina_server.shared.files import NewFile
from benethos_officina_server.shared.packs import StoredPack

# Two whole parts and a little more. Each part looks different.
LARGE = b"a" * FILE_PART + b"b" * FILE_PART + b"end"


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter(
        "parking",
        description="Counts cars.",
        instructions="## Tone\n\nWrite short sentences.",
        repository="parking-lot",
        folders=("plans",),
        links=({"name": "docs", "address": "https://docs.example/", "inside": False},),
    )


async def _texts(*texts: str) -> AsyncIterator[str]:
    for one in texts:
        yield one


async def _contents(api: AsyncClient, project_id: UUID) -> dict[str, bytes]:
    """Download a project. Return what each file of the archive holds."""
    answer = await api.get(f"/api/projects/{project_id}/download")
    assert answer.status_code == 200, answer.text
    with ZipFile(BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        return {name: archive.read(name) for name in archive.namelist()}


async def test_the_archive_holds_the_newest_files_of_both_sides(
    api: AsyncClient, project: Project, database: Database, threads: Threads
) -> None:
    url = f"/api/projects/{project.id}/files"
    for name, content in (
        ("fees.csv", b"old"),
        ("fees.csv", LARGE),
        ("empty.txt", b""),
        ("chart.png", b"\x89PNG"),
    ):
        assert (await api.post(f"{url}/{name}", content=content)).status_code == 201
    thread = await threads.open(project.id, "Count", None)
    run_id = await threads.enter(thread.id, "a")
    async with database.transaction() as data:
        new = NewFile(uuid4(), project.id, "report.md", 6, run_id)
        await data.files.begin(new)
        await data.files.add_part(new.id, 1, b"report")
        await data.files.finish(new.id)
        # Nobody sees a file whose parts are not all there.
        await data.files.begin(NewFile(uuid4(), project.id, "half.md", 6, run_id))
    answer = await api.get(f"/api/projects/{project.id}/results/download")
    told = answer.headers
    assert told["content-disposition"] == 'attachment; filename="parking-results.zip"'
    assert (told["content-type"], "content-length" in told) == (
        "application/zip",
        False,
    )
    with ZipFile(BytesIO(answer.content)) as archive:
        assert archive.namelist() == ["results/report.md"]
        assert archive.read("results/report.md") == b"report"

    found = await _contents(api, project.id)
    begin, end = described(project).split("## Links")
    told = found["project.md"].decode()
    assert told.startswith(begin)
    assert "\n\n## Memory\n\nIts memory is empty.\n\n## Histories\n\n" in told
    assert told.endswith(f"\n\n## Links{end}")
    # Other tests say what else lies in it.
    sides = ("attachments/", "results/")
    assert {one: found[one] for one in found if one.startswith(sides)} == {
        "attachments/chart.png": b"\x89PNG",
        "attachments/empty.txt": b"",
        "attachments/fees.csv": LARGE,
        "results/report.md": b"report",
    }


async def test_days_and_times_are_those_of_the_machine(
    api: AsyncClient,
    project: Project,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    far_east = timezone(timedelta(hours=14))
    monkeypatch.setattr(times, "of_this_machine", lambda at: at.astimezone(far_east))
    late = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
    packed = StoredPack(
        id=uuid4(),
        project_id=project.id,
        state=PackState.READY,
        attempt=1,
        asked_at=late,
        changed_at=late,
        wanted=None,
        states=None,
        states_at=None,
        commit="a" * 40,
        committed_at=late,
        branch=None,
        size=1,
        left_out=(),
        more_left_out=0,
        reason=None,
    )
    assert "of 2027-01-01" in described(project, packed)
    await api.post(f"/api/projects/{project.id}/files/a.txt", content=b"a")
    async with database.transaction() as data:
        [saved] = await data.files.newest(project.id)
    answer = await api.get(f"/api/projects/{project.id}/download")
    with ZipFile(BytesIO(answer.content)) as archive:
        entry = archive.getinfo("attachments/a.txt")
    there = saved.saved_at.astimezone(far_east)
    # An archive keeps every second one.
    assert entry.date_time[:5] == there.timetuple()[:5]


async def test_what_is_written_about_a_project(
    project: Project, projects: Projects
) -> None:
    assert described(project) == (
        "# parking\n\nCounts cars.\n\n"
        "## Repository\n\nThe project has the repository `parking-lot`. It is not in"
        " this archive.\n\n"
        "## Links\n\n- docs: https://docs.example/\n\n"
        "## Folders at the workers\n\n- plans\n\n"
        "## Instructions\n\n## Tone\n\nWrite short sentences.\n"
    )
    assert described(await projects.enter("empty")) == "# empty\n"


async def test_a_part_of_texts_is_named_and_packed(project: Project) -> None:
    async def files() -> AsyncIterator[TextFile]:
        at = datetime(2026, 12, 31, tzinfo=UTC)
        yield TextFile("plans/one.md", at, "\u00c4 whole.")
        yield TextFile("plans/two.md", at, _texts("In ", "", "pieces."))
        yield TextFile("plans/three.md", at, _texts())

    part = PartOfArchive("Plans", "What is planned.", files())
    assert "\n\n## Plans\n\nWhat is planned.\n\n" in described(project, None, [part])
    pieces = pack(project, {}, cast(Files, None), parts=[part])
    with ZipFile(BytesIO(b"".join([piece async for piece in pieces]))) as archive:
        assert archive.testzip() is None
        found = {one: archive.read(one).decode() for one in archive.namelist()}
    assert list(found)[0] == "project.md"
    assert list(found.values())[1:] == ["\u00c4 whole.", "In pieces.", ""]


async def test_a_browser_takes_the_archive_as_a_download(
    api: AsyncClient, project: Project
) -> None:
    told = (await api.get(f"/api/projects/{project.id}/download")).headers
    assert told["content-type"] == "application/zip"
    assert told["content-disposition"] == 'attachment; filename="parking.zip"'
    assert told["x-content-type-options"] == "nosniff"
    assert "content-length" not in told


async def test_an_archived_project_can_be_downloaded(
    api: AsyncClient, project: Project
) -> None:
    await api.post(f"/api/projects/{project.id}/files/a.txt", content=b"a")
    assert (await api.post(f"/api/projects/{project.id}/archive")).status_code == 200
    assert (await _contents(api, project.id))["attachments/a.txt"] == b"a"


async def test_what_cannot_be_downloaded(api: AsyncClient, projects: Projects) -> None:
    for path in ("download", "results/download"):
        assert (await api.get(f"/api/projects/{uuid4()}/{path}")).status_code == 404
    on_disk = await projects.enter("on-a-disk", files_at=FilePlace.DISK)
    refused = await api.get(f"/api/projects/{on_disk.id}/results/download")
    assert refused.status_code == 409
    assert "on a disk of the workers" in refused.json()["detail"]


async def test_a_file_that_is_removed_meanwhile_is_still_packed(
    project: Project, files: Files, database: Database
) -> None:
    for name in ("a.txt", "b.txt"):
        await files.save(project.id, name, b"a")
    chosen = await EveryFile(database).of_project(project)
    pieces = pack(project, chosen.placed, files)
    received = [await anext(pieces)]
    await files.remove(project.id, "b.txt")
    async for piece in pieces:
        received.append(piece)
    with ZipFile(BytesIO(b"".join(received))) as archive:
        assert archive.read("attachments/b.txt") == b"a"


async def test_an_archive_that_broke_off_is_no_archive(
    project: Project, files: Files, removed_files: RemovedFiles, database: Database
) -> None:
    for name in ("a.txt", "b.txt"):
        await files.save(project.id, name, b"a")
    chosen = await EveryFile(database).of_project(project)
    pieces = pack(project, chosen.placed, files)
    received = [await anext(pieces), await anext(pieces)]
    await files.remove(project.id, "b.txt")
    [gone] = (await removed_files.page(project.id)).files
    await removed_files.delete(project.id, gone.id)
    with pytest.raises(UnknownFileError):
        async for piece in pieces:
            received.append(piece)
    with pytest.raises(BadZipFile):
        ZipFile(BytesIO(b"".join(received)))


async def test_a_download_can_end_early(
    project: Project, files: Files, database: Database
) -> None:
    await files.save(project.id, "a.bin", LARGE)
    chosen = await EveryFile(database).of_project(project)
    pieces = pack(project, chosen.placed, files)
    await anext(pieces)
    await anext(pieces)
    await pieces.aclose()  # type: ignore[attr-defined]
