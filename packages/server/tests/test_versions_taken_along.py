"""A person takes every version of the files of a project along."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author, FilePlace
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.copies import files_folder_of
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.shared import times
from benethos_officina_server.shared.files import NewFile

THEN = "2001-02-03 04:05 (UTC+00:00)"


@pytest.fixture(autouse=True)
def one_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let every time of this machine be the same one."""
    at = datetime(2001, 2, 3, 4, 5, 6, tzinfo=UTC)
    monkeypatch.setattr(times, "of_this_machine", lambda _: at)


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking")


async def _archive(api: AsyncClient, project_id: UUID) -> dict[str, str]:
    """Download a project. Return what it has of files, and what is said about them."""
    answer = await api.get(f"/api/projects/{project_id}/download")
    assert answer.status_code == 200, answer.text
    beside = ("attachments/", "results/", "older-versions/", "removed/", "files.md")
    with ZipFile(BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        names = [one for one in archive.namelist() if one.startswith(beside)]
        return {one: archive.read(one).decode() for one in names}


async def _set(database: Database, values: str) -> None:
    """Change what is stored about files, as nothing in the server does it."""
    async with database.transaction() as data:
        await data.files._connection.execute(text(f"UPDATE files SET {values}"))


async def test_every_version_goes_along_with_a_list(
    api: AsyncClient,
    project: Project,
    database: Database,
    threads: Threads,
    signed_in: Any,
) -> None:
    url, by = f"/api/projects/{project.id}/files", signed_in.user["name"]
    for name, content in (
        ("fees.csv", b"1"),
        ("plan.md", b"A plan."),
        ("fees.csv", b"1;2"),
        ("fees.csv", b"1;2;3"),
    ):
        assert (await api.post(f"{url}/{name}", content=content)).status_code == 201
    thread = await threads.open(project.id, "Count the fees", None)
    run_id = await threads.enter(thread.id, "a")
    async with database.transaction() as data:
        for content in (b"one", b"two"):
            new = NewFile(uuid4(), project.id, "report.md", 3, run_id, "docs/report.md")
            await data.files.begin(new)
            await data.files.add_part(new.id, 1, content)
            await data.files.finish(new.id)
    found = await _archive(api, project.id)
    listed = found.pop("files.md")
    assert found == {
        "attachments/fees.csv": "1;2;3",
        "older-versions/attachments/fees.csv/version-2.csv": "1;2",
        "older-versions/attachments/fees.csv/version-1.csv": "1",
        "attachments/plan.md": "A plan.",
        "results/report.md": "two",
        "older-versions/results/report.md/version-1.md": "one",
    }
    of_run = f'saved by run 1 of the thread "Count the fees" on {THEN}'
    copy = "a copy of `docs/report.md`"
    assert listed == (
        "# The files of parking\n\n"
        "## Attachments\n\n"
        "- `fees.csv`\n"
        f"  - Version 3, 5 bytes, saved by {by} on {THEN}: `attachments/fees.csv`\n"
        f"  - Version 2, 3 bytes, saved by {by} on {THEN}:"
        " `older-versions/attachments/fees.csv/version-2.csv`\n"
        f"  - Version 1, 1 byte, saved by {by} on {THEN}:"
        " `older-versions/attachments/fees.csv/version-1.csv`\n"
        "- `plan.md`\n"
        f"  - Version 1, 7 bytes, saved by {by} on {THEN}: `attachments/plan.md`\n\n"
        "## Results\n\n"
        "- `report.md`\n"
        f"  - Version 2, 3 bytes, {copy}, {of_run}: `results/report.md`\n"
        f"  - Version 1, 3 bytes, {copy}, {of_run}:"
        " `older-versions/results/report.md/version-1.md`\n"
    )


async def test_a_removed_file_goes_along_as_long_as_it_can_come_back(
    api: AsyncClient, project: Project, database: Database, signed_in: Any
) -> None:
    url = f"/api/projects/{project.id}/files/fees.csv"
    # The name is used again after each removal.
    for contents in ((b"old",), (b"1", b"2"), (b"new",)):
        for content in contents:
            assert (await api.post(url, content=content)).status_code == 201
        if contents != (b"new",):
            assert (await api.delete(url)).is_success
    found = await _archive(api, project.id)
    listed = found.pop("files.md")
    assert found == {
        "attachments/fees.csv": "new",
        "removed/1-fees.csv/version-2.csv": "2",
        "removed/1-fees.csv/version-1.csv": "1",
        "removed/2-fees.csv/version-1.csv": "old",
    }
    by = signed_in.user["name"]
    gone = f"removed by {by} on {THEN}. It can be brought back until {THEN}."
    assert listed.split("\n\n## Removed files\n\n")[1] == (
        f"- `fees.csv`, {gone}\n"
        f"  - Version 2, 1 byte, saved by {by} on {THEN}:"
        " `removed/1-fees.csv/version-2.csv`\n"
        f"  - Version 1, 1 byte, saved by {by} on {THEN}:"
        " `removed/1-fees.csv/version-1.csv`\n"
        f"- `fees.csv`, {gone}\n"
        f"  - Version 1, 3 bytes, saved by {by} on {THEN}:"
        " `removed/2-fees.csv/version-1.csv`\n"
    )
    # Nobody can bring them back any more, also when they are not deleted yet.
    await _set(database, "removed_at = removed_at - interval '31 days'")
    found = await _archive(api, project.id)
    assert list(found) == ["attachments/fees.csv", "files.md"]
    assert "Removed files" not in found["files.md"]


async def test_the_coordinator_or_nobody_known_removed_a_file(
    api: AsyncClient, project: Project, database: Database
) -> None:
    for name in ("a.txt", "b.txt"):
        url = f"/api/projects/{project.id}/files/{name}"
        assert (await api.post(url, content=b"a")).status_code == 201
        async with database.transaction() as data:
            await data.files.remove(project.id, name, Author.COORDINATOR)
    await _set(database, "removed_by = NULL WHERE name = 'a.txt'")
    listed = (await _archive(api, project.id))["files.md"]
    assert f"- `b.txt`, removed by the coordinator on {THEN}. It can" in listed
    assert f"- `a.txt`, removed on {THEN}. It can" in listed


async def test_files_on_a_disk_are_in_the_list_alone(
    api: AsyncClient,
    projects: Projects,
    database: Database,
    threads: Threads,
    signed_in: Any,
) -> None:
    project = await projects.enter("on-a-disk", files_at=FilePlace.DISK)
    not_here = (
        "# The files of on-a-disk\n\nThey lie on a disk of the workers and are not in"
        " this archive. This is the list of those that agents saved.\n\n"
    )
    found = await _archive(api, project.id)
    assert found == {"files.md": f"{not_here}No agent saved one.\n"}

    thread = await threads.open(project.id, "Count the fees", None)
    run_id = await threads.enter(thread.id, "a")
    async with database.transaction() as data:
        for name, version in (("report.md", 1), ("report.md", 2), ("old.md", 1)):
            new = NewFile(uuid4(), project.id, name, 3, run_id)
            await data.files.put_in_list(new, version)
    assert (await api.delete(f"/api/projects/{project.id}/files/old.md")).is_success
    saved = f'3 bytes, saved by run 1 of the thread "Count the fees" on {THEN}'
    gone = f"removed by {signed_in.user['name']} on {THEN}"
    assert await _archive(api, project.id) == {
        "files.md": (
            f"{not_here}## Results\n\n- `report.md`\n"
            f"  - Version 2, {saved}\n  - Version 1, {saved}\n\n"
            f"## Removed files\n\n"
            f"- `old.md`, {gone}. It can be brought back until {THEN}.\n"
            f"  - Version 1, {saved}\n"
        )
    }


async def test_the_archive_says_why_it_has_no_files_of_a_disk(
    api: AsyncClient, projects: Projects
) -> None:
    project = await projects.enter("on-a-disk", files_at=FilePlace.DISK)
    answer = await api.get(f"/api/projects/{project.id}/download")
    with ZipFile(BytesIO(answer.content)) as archive:
        told = archive.read("project.md").decode()
        # The rest goes along as from any other project.
        assert {"project.json", "changes.md"} <= set(archive.namelist())
    assert "The files of this project are not in this archive. They lie on a" in told
    assert f"The name of their folder there ends with `{project.id}`." in told
    assert str(files_folder_of(project)).endswith(str(project.id))


async def test_a_project_without_files_says_so(
    api: AsyncClient, project: Project
) -> None:
    found = await _archive(api, project.id)
    assert found == {"files.md": "# The files of parking\n\nIt has none.\n"}


async def test_the_files_of_the_console_name_it(
    api: AsyncClient, console: UUID, database: Database, threads: Threads
) -> None:
    project_id = (await threads.one(console)).project_id
    assert project_id is not None
    run_id = await threads.enter(console, "a")
    async with database.transaction() as data:
        side = FileSide.ATTACHMENTS
        new = NewFile(uuid4(), project_id, "a.md", 1, run_id, None, side)
        await data.files.begin(new)
        await data.files.add_part(new.id, 1, b"a")
        await data.files.finish(new.id)
    found = await _archive(api, project_id)
    assert found["attachments/a.md"] == "a"
    told = f"Version 1, 1 byte, saved by run 1 of the console on {THEN}: `attachments/"
    assert told in found["files.md"]
