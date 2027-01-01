"""A removed file is kept for some time. A person brings it back or deletes it."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import FilePlace
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects import removed_files as module
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.shared.files import NewFile


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking")


class Pages:
    """What a person does on the pages of a project."""

    def __init__(self, api: AsyncClient, project_id: UUID) -> None:
        self._api = api
        self._url = f"/api/projects/{project_id}"

    async def save(self, name: str, *contents: bytes, side: str = "") -> None:
        query = {"belongs_to": side} if side else {}
        for content in contents:
            path = f"{self._url}/files/{name}"
            saved = await self._api.post(path, content=content, params=query)
            assert saved.status_code == 201, saved.text

    async def remove(self, *names: str) -> None:
        for name in names:
            gone = await self._api.delete(f"{self._url}/files/{name}")
            assert gone.status_code == 204, gone.text

    async def content(self, name: str, version: int) -> bytes:
        path = f"{self._url}/files/{name}/content"
        return (await self._api.get(path, params={"version": version})).content

    async def names(self) -> list[str]:
        listed = (await self._api.get(f"{self._url}/files")).json()
        return [one["name"] for one in listed]

    async def removed(self, **query: Any) -> dict[str, Any]:
        answer = await self._api.get(f"{self._url}/removed-files", params=query)
        assert answer.status_code == 200, answer.text
        page: dict[str, Any] = answer.json()
        return page

    async def bring_back(self, removed_id: str, name: str | None = None) -> Response:
        path = f"{self._url}/removed-files/{removed_id}/bring-back"
        if name is None:
            return await self._api.post(path)
        return await self._api.post(path, json={"name": name})

    async def delete(self, removed_id: str) -> Response:
        return await self._api.delete(f"{self._url}/removed-files/{removed_id}")


@pytest.fixture
def pages(api: AsyncClient, project: Project) -> Pages:
    return Pages(api, project.id)


async def _wait(database: Database, days: int) -> None:
    """Let every removal be so many days older."""
    async with database.transaction() as data:
        await data.files._connection.execute(
            text(
                "UPDATE file_removals"
                " SET removed_at = removed_at - make_interval(days => :d)"
            ),
            {"d": days},
        )


async def _stored(database: Database, table: str = "files") -> int:
    query = text(f"SELECT count(*) FROM {table}")
    async with database.transaction() as data:
        return int(await data.files._connection.scalar(query) or 0)


async def test_a_removed_file_comes_back_with_its_versions(
    pages: Pages, signed_in: Any
) -> None:
    await pages.save("fees.csv", b"one", b"four")
    await pages.remove("fees.csv")
    assert await pages.names() == []
    page = await pages.removed()
    assert (page["more"], page["total"]) == (False, 1)
    [gone] = page["files"]
    removed_at = datetime.fromisoformat(gone.pop("removed_at"))
    gone_at = datetime.fromisoformat(gone.pop("gone_at"))
    assert gone_at - removed_at == timedelta(days=30)
    assert gone == {
        "id": gone["id"],
        "name": "fees.csv",
        "kind": "text/csv",
        "belongs_to": "attachments",
        "size": 4,
        "versions": 2,
        "name_taken": False,
        "removed_by": "person",
        "removed_by_user": signed_in.user,
    }

    back = await pages.bring_back(gone["id"])
    assert back.status_code == 200, back.text
    assert (back.json()["name"], back.json()["version"]) == ("fees.csv", 2)
    assert await pages.content("fees.csv", 1) == b"one"
    assert (await pages.removed())["files"] == []
    assert (await pages.bring_back(gone["id"])).status_code == 404
    # The next version follows those that came back.
    await pages.save("fees.csv", b"three")
    assert await pages.content("fees.csv", 3) == b"three"


async def test_a_name_that_is_taken_needs_another(pages: Pages) -> None:
    await pages.save("fees.csv", b"old")
    await pages.remove("fees.csv")
    # The name is free, and its versions begin anew.
    await pages.save("fees.csv", b"new")
    await pages.save("rates.csv", b"a")
    [gone] = (await pages.removed())["files"]
    assert gone["name_taken"] is True
    for name in (None, "fees.csv", "rates.csv"):
        refused = await pages.bring_back(gone["id"], name)
        assert refused.status_code == 409
        assert "already" in refused.json()["detail"]
    assert (await pages.bring_back(gone["id"], "no/name")).status_code == 422
    back = await pages.bring_back(gone["id"], "old-fees.csv")
    assert (back.status_code, back.json()["name"]) == (200, "old-fees.csv")
    assert await pages.content("old-fees.csv", 1) == b"old"
    assert await pages.content("fees.csv", 1) == b"new"


async def test_a_text_keeps_the_name_it_knows_under_a_new_one(
    api: AsyncClient, pages: Pages, project: Project
) -> None:
    sent = await api.post("/api/files/fees.csv", content=b"1;2")
    threads = f"/api/projects/{project.id}/threads"
    thread = (await api.post(threads, json={"title": "Work"})).json()["id"]
    body = {"task": "Read fees.csv.", "attachments": [sent.json()["id"]]}
    assert (await api.post(f"/api/threads/{thread}/runs", json=body)).status_code == 201

    async def known() -> tuple[str, str | None]:
        [run] = (await api.get(f"/api/threads/{thread}/runs")).json()
        [file] = run["attachments"]
        return file["name"], file["named_before"]

    async def bring_back_as(old: str, name: str) -> None:
        await pages.remove(old)
        [gone] = (await pages.removed())["files"]
        assert (await pages.bring_back(gone["id"], name)).status_code == 200

    await bring_back_as("fees.csv", "fees.csv")
    assert await known() == ("fees.csv", None)
    await bring_back_as("fees.csv", "fees-old.csv")
    assert await known() == ("fees-old.csv", "fees.csv")
    # The first name counts.
    await bring_back_as("fees-old.csv", "fees-first.csv")
    assert await known() == ("fees-first.csv", "fees.csv")
    # Under the first name it has no former one. Under a new one it has it again.
    await bring_back_as("fees-first.csv", "fees.csv")
    assert await known() == ("fees.csv", None)
    await bring_back_as("fees.csv", "fees-last.csv")
    assert await known() == ("fees-last.csv", "fees.csv")


async def test_a_name_in_other_capital_letters_needs_another(pages: Pages) -> None:
    await pages.save("fees.csv", b"old")
    await pages.remove("fees.csv")
    # A removed name is free, also in other letters.
    await pages.save("Fees.csv", b"new")
    [gone] = (await pages.removed())["files"]
    refused = await pages.bring_back(gone["id"])
    assert refused.status_code == 409
    assert "capital letters" in refused.json()["detail"]
    assert (await pages.bring_back(gone["id"], "FEES.csv")).status_code == 409
    assert (await pages.bring_back(gone["id"], "fees-old.csv")).status_code == 200
    assert await pages.names() == ["Fees.csv", "fees-old.csv"]


async def test_each_removal_of_a_name_stands_for_itself(pages: Pages) -> None:
    for content in (b"first", b"second!"):
        await pages.save("fees.csv", content)
        await pages.remove("fees.csv")
    last, first = (await pages.removed())["files"]
    assert (last["size"], first["size"]) == (7, 5)
    assert (await pages.bring_back(first["id"])).status_code == 200
    [left] = (await pages.removed())["files"]
    assert (left["id"], left["name_taken"]) == (last["id"], True)


async def test_removed_files_come_in_pages_with_filters(
    pages: Pages, files: Files, project: Project
) -> None:
    result = NewFile(
        uuid4(), project.id, "fees-report.md", 0, run_id=None, by_id=uuid4()
    )
    async with files._database.transaction() as data:
        await data.files.begin(result)
        await data.files.finish(result.id)
    names = ["fees-a.csv", "fees-b.csv", "plan.md"]
    for name in names:
        await pages.save(name, b"a")
    await pages.remove("fees-report.md", *names)

    async def found(**query: Any) -> tuple[list[str], bool, int]:
        page = await pages.removed(**query)
        return [one["name"] for one in page["files"]], page["more"], page["total"]

    every = [*reversed(names), "fees-report.md"]
    assert await found() == (every, False, 4)
    assert await found(most=1, skip=1) == (["fees-b.csv"], True, 4)
    assert await found(belongs_to="results") == (["fees-report.md"], False, 1)
    given = {"belongs_to": "attachments", "text": "CSV fees"}
    assert await found(**given) == (["fees-b.csv", "fees-a.csv"], False, 2)


async def test_a_file_is_deleted_for_good(pages: Pages, database: Database) -> None:
    await pages.save("fees.csv", b"one", b"two")
    await pages.save("plan.md", b"a")
    await pages.remove("fees.csv")
    [gone] = (await pages.removed())["files"]
    assert (await pages.delete(gone["id"])).status_code == 204
    assert (await pages.removed())["total"] == 0
    assert (await pages.delete(gone["id"])).status_code == 404
    assert await _stored(database) == 1
    assert await _stored(database, "file_parts") == 1
    assert await pages.names() == ["plan.md"]


async def test_a_file_that_is_being_deleted_does_not_come_back(
    pages: Pages,
    project: Project,
    database: Database,
    until_waiting: Callable[[int], Awaitable[None]],
) -> None:
    await pages.save("fees.csv", b"one", b"two")
    await pages.remove("fees.csv")
    [gone] = (await pages.removed())["files"]
    async with asyncio.timeout(20), asyncio.TaskGroup() as group:
        async with database.transaction() as data:
            # The first half of a deletion. The versions are its second half.
            held = text("SELECT id FROM file_removals FOR UPDATE")
            await data.files._connection.execute(held)
            back = group.create_task(pages.bring_back(gone["id"]))
            await until_waiting(1)
            await data.removed_files.delete(UUID(gone["id"]))
    assert back.result().status_code == 404
    assert await _stored(database) == 0
    async with database.transaction() as data:
        [newest] = await data.project_steps.some(project.id, None, 1)
    assert newest.what == "file_removed"


async def test_a_removal_is_stored_as_long_as_its_versions(
    pages: Pages, database: Database
) -> None:
    await pages.save("fees.csv", b"one", b"two")
    await pages.save("plan.md", b"a", b"b")
    await pages.remove("fees.csv", "plan.md")
    assert await _stored(database, "file_removals") == 2
    plan, fees = (await pages.removed())["files"]
    assert (await pages.bring_back(fees["id"])).status_code == 200
    assert (await pages.delete(plan["id"])).status_code == 204
    assert await _stored(database, "file_removals") == 0
    assert await _stored(database) == 2


async def test_after_30_days_a_file_is_gone(
    pages: Pages, database: Database, removed_files: RemovedFiles
) -> None:
    await pages.save("fees.csv", b"one")
    await pages.save("plan.md", b"a")
    await pages.remove("fees.csv")
    [gone] = (await pages.removed())["files"]
    await _wait(database, 29)
    await removed_files.delete_old()
    assert (await pages.removed())["total"] == 1
    await _wait(database, 1)
    # Nobody sees it, also before the server has deleted it.
    assert (await pages.removed())["total"] == 0
    assert (await pages.bring_back(gone["id"])).status_code == 404
    assert (await pages.delete(gone["id"])).status_code == 404
    assert await _stored(database) == 2
    await removed_files.delete_old()
    assert await _stored(database) == 1
    assert await pages.names() == ["plan.md"]


async def test_the_server_deletes_old_files_again_and_again(
    removed_files: RemovedFiles,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    stop, times = asyncio.Event(), 0

    async def delete_old() -> None:
        nonlocal times
        times += 1
        if times == 1:
            raise OSError("a secret")
        if times == 3:
            stop.set()

    monkeypatch.setattr(removed_files, "delete_old", delete_old)
    async with asyncio.timeout(5):
        await removed_files.run(stop, interval=0.01)
    assert times == 3
    assert caplog.messages == ["No old file was deleted: OSError"]


async def test_on_a_disk_a_file_keeps_its_name(
    projects: Projects, api: AsyncClient, database: Database
) -> None:
    project = await projects.enter("on-a-disk", files_at=FilePlace.DISK)
    pages = Pages(api, project.id)
    new = NewFile(uuid4(), project.id, "a.txt", 1, run_id=None, by_id=uuid4())
    async with database.transaction() as data:
        await data.files.put_in_list(new, 1)
    await pages.remove("a.txt")
    [gone] = (await pages.removed())["files"]
    refused = await pages.bring_back(gone["id"], "b.txt")
    assert refused.status_code == 409
    assert "under its old name" in refused.json()["detail"]
    assert (await pages.bring_back(gone["id"], "a.txt")).status_code == 200
    assert await pages.names() == ["a.txt"]


async def test_a_file_of_another_project_is_unknown(
    pages: Pages, projects: Projects, api: AsyncClient
) -> None:
    await pages.save("fees.csv", b"one")
    await pages.remove("fees.csv")
    [gone] = (await pages.removed())["files"]
    other = Pages(api, (await projects.enter("lots")).id)
    unknown = Pages(api, uuid4())
    for one in (other, unknown):
        assert (await one.bring_back(gone["id"])).status_code == 404
        assert (await one.delete(gone["id"])).status_code == 404
    answer = await api.get(f"/api/projects/{uuid4()}/removed-files")
    assert answer.status_code == 404
    assert (await pages.removed())["total"] == 1


async def test_another_site_brings_nothing_back(
    pages: Pages, api: AsyncClient, project: Project
) -> None:
    await pages.save("fees.csv", b"one")
    await pages.remove("fees.csv")
    [gone] = (await pages.removed())["files"]
    path = f"/api/projects/{project.id}/removed-files/{gone['id']}"
    other = {"Origin": "https://other.example"}
    answer = await api.post(f"{path}/bring-back", headers=other)
    assert answer.status_code == 403
    assert (await api.delete(path, headers=other)).status_code == 403


async def test_a_page_says_until_when_a_file_is_kept(
    removed_files: RemovedFiles, files: Files, project: Project
) -> None:
    await files.save(project.id, "a.txt", b"a")
    await files.remove(project.id, "a.txt")
    page = await removed_files.page(project.id, FileSide.ATTACHMENTS)
    [one] = page.files
    assert module.gone_at(one) == one.removed_at + timedelta(days=module.DAYS_KEPT)
