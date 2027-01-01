"""A person clears the archives of a memory. What an entry in use needs stays."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import TakeBackPoint, TakeInPoint
from benethos_officina_common.states import PointState
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


class Archive:
    """Asks the API for the archives of a project."""

    def __init__(self, api: AsyncClient, project_id: UUID) -> None:
        self._api = api
        self.path = f"/api/projects/{project_id}/memory/archive"

    async def read(self) -> dict[str, Any]:
        found: dict[str, Any] = (await self._api.get(self.path)).json()
        return found

    async def would_go(self, what: str) -> tuple[int, int]:
        """Return how many points go, and how many lose their original."""
        clearing = (await self.read())[what]
        return clearing["points"], clearing["lose_original"]

    async def clear(self, what: str, seen: str | None = None) -> Any:
        seen = seen or (await self.read())[what]["seen"]
        body = {"what": what, "seen": seen}
        return await self._api.post(f"{self.path}/clearing", json=body)


@pytest.fixture
def archive(api: AsyncClient, project: Any) -> Archive:
    return Archive(api, project.project_id)


async def _point(api: AsyncClient, number: int) -> dict[str, Any]:
    answer = await api.get(f"/api/points/{number}")
    assert answer.status_code == 200, answer.text
    found: dict[str, Any] = answer.json()
    return found


async def _use(project: Any, *offers: int) -> None:
    coordinator, _ = await project.coordinate()
    for one in offers:
        await coordinator.told(
            TakeInPoint(point=one, text=None, reason="", replaces=None)
        )
    await coordinator.family.finish(coordinator.root)


async def test_only_what_nothing_refers_to_goes_first(
    project: Any, archive: Archive, api: AsyncClient, threads: Threads
) -> None:
    thread = await project.thread()
    run = await project.begin(thread)
    child = await run.spawn("all")
    taken = await run.mark(child, text="Two gates.")
    left = await run.mark(child, text="A crow.")
    gone = await run.mark(text="Three gates.")
    await run.told(TakeBackPoint(point=gone, reason="Wrong."))
    await run.family.finish(child)
    await run.told(TakeInPoint(point=taken, text=None, reason="", replaces=None))
    await run.family.finish(run.root)
    whole = await archive.read()
    # The three of the child and of its parent that ended, and none of the thread.
    assert (whole["points"], whole["full"]) == (4, False)
    assert await archive.would_go("with_originals") == (0, 0)

    await threads.close(thread)
    whole = await archive.read()
    assert whole["points"] == 5
    assert await archive.would_go("unreferenced") == (2, 0)
    # The offer waits for the coordinator, so its originals stay.
    assert await archive.would_go("with_originals") == (2, 0)
    after = (await archive.clear("unreferenced")).json()
    assert after["points"] == 3
    assert after["size"] == whole["size"] - whole["unreferenced"]["size"]
    assert after["unreferenced"]["points"] == 0
    assert (await api.get(f"/api/points/{left}")).status_code == 404
    listed = (await api.get(f"/api/runs/{run.family.run_id}/points")).json()
    assert [one["id"] for one in listed][0] == taken
    assert len(listed) == 2
    (entry,) = await project.entries()
    chain = await _point(api, entry.id)
    assert [one["id"] for one in chain["originals"]][-1] == taken


async def test_a_note_that_was_taken_back_goes(
    project: Any, archive: Archive, api: AsyncClient
) -> None:
    url = f"/api/projects/{project.project_id}/notes"
    stays, goes = [
        (await api.post(url, json={"text": text})).json()["id"]
        for text in ("Ask Ada.", "Ask Ben.")
    ]
    assert (await archive.read())["points"] == 0
    taken_back = await api.post(f"/api/points/{goes}/take-back", json={})
    assert taken_back.status_code == 200
    whole = await archive.read()
    assert (whole["points"], whole["size"]) == (1, whole["unreferenced"]["size"])
    for what in ("unreferenced", "with_originals"):
        assert await archive.would_go(what) == (1, 0)
    assert (await archive.clear("unreferenced")).json()["points"] == 0
    assert (await api.get(f"/api/points/{goes}")).status_code == 404
    assert [one["id"] for one in (await api.get(url)).json()] == [stays]


async def test_an_entry_out_of_use_loses_its_originals(
    project: Any, archive: Archive, api: AsyncClient, threads: Threads
) -> None:
    thread = await project.thread()
    wrong, right = await project.leave(thread, "Two gates.", "They are red.")
    await _use(project, wrong, right)
    await threads.close(thread)
    assert (await api.post(f"/api/points/{wrong}/block", json={})).status_code == 200
    # The console stays open, and nothing of it goes.
    assert await archive.would_go("unreferenced") == (0, 0)
    # The entry in use keeps the point of its thread and the one of the agent.
    assert await archive.would_go("with_originals") == (2, 1)
    assert (await archive.clear("with_originals")).status_code == 200
    chain = await _point(api, wrong)
    assert (chain["original_removed"], chain["made_from"]) == (True, None)
    assert chain["originals"] == []
    assert (chain["steps"][-1]["what"], chain["steps"][-1]["by"]) == (
        "original_removed",
        "person",
    )
    assert len((await _point(api, right))["originals"]) == 2
    listed = (await api.get(f"/api/threads/{thread}/points")).json()
    assert [one["text"] for one in listed] == ["They are red."]

    # What was decided before can still be taken back, and used again.
    back = await api.post(f"/api/points/{wrong}/undo", json={})
    assert (back.status_code, back.json()["state"]) == (200, "in_use")
    assert back.json()["original_removed"]
    again = await api.post(f"/api/points/{wrong}/undo", json={})
    assert again.status_code == 409
    run = await project.begin(await project.thread("Gates"))
    async with project.database.transaction() as data:
        assert (await data.points.one(wrong)).state == PointState.IN_USE
    await run.family.finish(run.root)


async def test_an_entry_out_of_date_is_used_again_without_its_original(
    project: Any, archive: Archive, api: AsyncClient, threads: Threads
) -> None:
    thread = await project.thread()
    (old,) = await project.leave(thread, "Two gates.")
    await _use(project, old)
    await threads.close(thread)
    new = {"kind": "fact", "text": "Three gates.", "replaces": [old]}
    path = f"/api/projects/{project.project_id}/points"
    assert (await api.post(path, json=new)).status_code == 201
    assert (await archive.clear("with_originals")).status_code == 200
    back = await api.post(f"/api/points/{old}/use-again", json={})
    assert (back.status_code, back.json()["state"]) == (200, "in_use")


async def test_an_undo_does_not_name_a_successor_that_was_removed(
    project: Any, archive: Archive, api: AsyncClient, threads: Threads
) -> None:
    thread = await project.thread()
    (first,) = await project.leave(thread, "Two gates.")
    (of_thread,) = await project.of_thread(thread)
    run = await project.begin(thread)
    await run.mark(text="Three gates.", corrects=of_thread.id)
    await run.family.finish(run.root)
    second = max(one.id for one in await project.entries())
    back = await api.post(f"/api/points/{first}/use-again", json={"both_hold": True})
    assert back.status_code == 200, back.text
    left = {"answer": "leave"}
    await api.post(f"/api/points/{second}/decision", json=left)
    await threads.close(thread)
    assert (await archive.clear("with_originals")).status_code == 200
    (kept,) = await project.of_thread(thread)
    assert (kept.id, kept.state) == (of_thread.id, PointState.IN_USE)
    undone = await api.post(f"/api/points/{first}/undo", json={})
    assert (undone.status_code, undone.json()["state"]) == (200, "out_of_date")
    (kept,) = await project.of_thread(thread)
    assert (kept.state, kept.replaced_by) == (PointState.OUT_OF_DATE, None)


async def test_a_closed_thread_keeps_a_point_that_no_entry_was_made_from(
    project: Any, archive: Archive, api: AsyncClient, threads: Threads
) -> None:
    thread = await project.thread()
    run = await project.begin(thread)
    # The thread does not come to rest between the two runs.
    waits = await threads.enter(thread, "b")
    await run.mark(text="Two gates.")
    await run.family.finish(run.root)
    (early,) = await project.of_thread(thread)
    second = project.marking_of(await project.work(waits))
    await second.mark(text="Three gates.", corrects=early.id)
    await second.family.finish(second.root)
    (entry,) = await project.entries()
    left = {"answer": "leave"}
    await api.post(f"/api/points/{entry.id}/decision", json=left)
    await threads.close(thread)
    # The points of both agents and the one of the thread that the entry came from.
    assert await archive.would_go("with_originals") == (3, 2)
    assert (await archive.clear("with_originals")).status_code == 200
    (kept,) = (await api.get(f"/api/threads/{thread}/points")).json()
    assert (kept["id"], kept["original_removed"]) == (early.id, True)
    assert kept["replaced_by"] is None
    assert await archive.would_go("with_originals") == (0, 0)


async def test_no_more_goes_than_was_said(
    project: Any, archive: Archive, api: AsyncClient, threads: Threads
) -> None:
    thread, other = await project.thread(), await project.thread("Gates")
    (offer,) = await project.leave(thread, "Two gates.")
    await project.leave(other, "They are red.")
    await threads.close(thread)
    said = await archive.read()
    seen = said["with_originals"]["seen"]
    # A run that marks something changes nothing of it.
    run = await project.begin(other)
    await run.mark(text="A crow.")
    assert (await archive.read())["with_originals"]["seen"] == seen
    left = {"answer": "leave"}
    await api.post(f"/api/points/{offer}/decision", json=left)
    refused = await archive.clear("with_originals", seen)
    assert refused.status_code == 409
    assert refused.json()["detail"].startswith("What would be removed is not the same")
    assert (await archive.read())["with_originals"]["points"] == 2
    assert (await archive.clear("with_originals", "x")).status_code == 422


async def test_nothing_goes_while_a_closed_thread_works(
    project: Any, archive: Archive, threads: Threads
) -> None:
    thread = await project.thread()
    run = await project.begin(thread)
    gone = await run.mark(text="Three gates.")
    await run.told(TakeBackPoint(point=gone, reason="Wrong."))
    waits = await threads.enter(thread, "b")
    await threads.close(thread)
    await run.family.finish(run.root)
    assert (await archive.read())["points"] == 1
    assert await archive.would_go("unreferenced") == (0, 0)
    last = await project.work(waits)
    await last.finish(last.root)
    assert await archive.would_go("unreferenced") == (1, 0)


async def test_full_archives_stop_nothing(
    project: Any, archive: Archive, api: AsyncClient, projects: Projects
) -> None:
    async def says_full() -> tuple[bool, bool]:
        listed = (await api.get("/api/overview/projects")).json()["projects"]
        (one,) = [one for one in listed if one["id"] == str(project.project_id)]
        return (await archive.read())["full"], one["archive_full"]

    thread = await project.thread()
    await project.leave(thread, "Two gates.")
    assert await says_full() == (False, False)
    size = (await archive.read())["size"]
    async with project.database.transaction() as data:
        await data.projects.change(project.project_id, {"archive_size": size})
    assert await says_full() == (True, True)
    assert len(await project.leave(thread, "They are red.")) == 1


async def test_a_clearing_needs_a_project_that_is_there(
    project: Any, archive: Archive, api: AsyncClient, projects: Projects
) -> None:
    seen = (await archive.read())["unreferenced"]["seen"]
    await projects.archive(project.project_id)
    assert (await archive.read())["points"] == 0
    refused = await archive.clear("unreferenced", seen)
    assert refused.json()["detail"] == "The project is in the archive."
    nowhere = Archive(api, uuid4())
    assert (await nowhere.clear("unreferenced", seen)).status_code == 404
    assert (await api.get(nowhere.path)).status_code == 404


async def test_the_points_of_a_run_and_of_a_thread_come_in_pages(
    project: Any, api: AsyncClient
) -> None:
    thread = await project.thread()
    run = await project.begin(thread)
    marked = [await run.mark(text=text) for text in ("One.", "Two.", "Three.")]
    await run.family.finish(run.root)
    path = f"/api/runs/{run.family.run_id}/points"
    first = (await api.get(path, params={"most": 2})).json()
    assert [one["id"] for one in first] == marked[:2]
    rest = (await api.get(path, params={"most": 2, "after": marked[1]})).json()
    assert [one["id"] for one in rest] == marked[2:]
    path = f"/api/threads/{thread}/points"
    whole = (await api.get(path)).json()
    assert len(whole) == 3
    last = {"most": 1, "after": whole[1]["id"]}
    assert (await api.get(path, params=last)).json() == whole[2:]
