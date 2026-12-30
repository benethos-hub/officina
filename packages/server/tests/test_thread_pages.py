"""The threads of a project come in pages, with filters and what is counted."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.tree import AskVerdict
from benethos_officina_common.states import Author
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.opening import open_thread
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.verdicts import Verdicts

Work = Callable[[UUID], Awaitable[Any]]
Page = Callable[..., Awaitable[dict[str, Any]]]


@pytest.fixture
async def project(projects: Projects) -> UUID:
    return (await projects.enter("parking", threads_at_work=9)).id


@pytest.fixture
def page(api: AsyncClient, project: UUID) -> Page:
    async def page(**query: str | int) -> dict[str, Any]:
        path = f"/api/projects/{project}/threads/page"
        answer = await api.get(path, params=query)
        assert answer.status_code == 200
        return dict(answer.json())

    return page


def _titles(page: dict[str, Any]) -> list[str]:
    return [one["title"] for one in page["threads"]]


async def test_a_page_goes_on_behind_the_last_thread(
    page: Page, project: UUID, threads: Threads
) -> None:
    empty = await page()
    assert (empty["threads"], empty["older"]) == ([], False)
    opened = [await threads.open(project, f"Thread {n}", None) for n in range(23)]
    first = await page()
    assert _titles(first) == [f"Thread {n}" for n in range(22, 2, -1)]
    assert first["older"]
    # One that is opened between two pages moves nothing.
    await threads.open(project, "Another one", None)
    second = await page(after=first["threads"][-1]["id"])
    assert _titles(second) == ["Thread 2", "Thread 1", "Thread 0"]
    assert not second["older"]
    third = await page(most=2, after=str(opened[3].id))
    assert (_titles(third), third["older"]) == (["Thread 2", "Thread 1"], True)
    # The numbers are those of all pages.
    assert third["by_state"]["every"] == 24


async def test_each_thread_says_how_it_stands(
    page: Page,
    project: UUID,
    threads: Threads,
    runs: Runs,
    verdicts: Verdicts,
    work: Work,
) -> None:
    names = ["new", "works", "asks", "confirms", "done", "fails", "stopped", "closed"]
    ids = {name: (await threads.open(project, name, None)).id for name in names}
    await threads.close(ids["closed"])
    begun = {}
    for name in names[1:7]:
        begun[name] = await work(await threads.enter(ids[name], "a task", "engineer"))
    await threads.enter(ids["works"], "another task")
    await begun["asks"].ask(begun["asks"].root)
    await begun["asks"].wait("ask")
    call = begun["confirms"]._call(begun["confirms"].root, "make", 2)
    await verdicts.ask(AskVerdict(**call, command="make", reason="Who knows?"))
    await begun["confirms"].wait("make")
    await begun["done"].finish(begun["done"].root)
    await begun["fails"].fail(begun["fails"].root)
    await runs.stop(begun["stopped"].run_id)

    whole = await page()
    found = {one["title"]: one for one in whole["threads"]}
    assert {name: one["standing"] for name, one in found.items()} == {
        "new": "new",
        "works": "working",
        "asks": "asks",
        "confirms": "asks",
        "done": "finished",
        # Both hold their line.
        "fails": "held",
        "stopped": "held",
        "closed": "closed",
    }
    works = found["works"]
    assert (works["runs"], works["in_line"], works["working"]) == (2, 1, True)
    last = works["last_run"]
    assert (last["place"], last["state"]) == (2, "waiting")
    assert (found["new"]["runs"], found["new"]["last_run"]) == (0, None)
    assert (found["asks"]["questions_waiting"], found["asks"]["commands_waiting"]) == (
        1,
        0,
    )
    assert (
        found["confirms"]["questions_waiting"],
        found["confirms"]["commands_waiting"],
    ) == (0, 1)
    assert whole["by_state"] == {
        "every": 8,
        "open": 7,
        "closed": 1,
        "working": 3,
        "waiting": 2,
        "outside": 0,
    }
    # A thread that asks is at work too.
    assert _titles(await page(state="working")) == ["confirms", "asks", "works"]
    assert _titles(await page(state="waiting")) == ["confirms", "asks"]
    assert _titles(await page(state="closed")) == ["closed"]
    assert len(_titles(await page(state="open"))) == 7

    # A line that is held waits for somebody once a run is behind it.
    await threads.enter(ids["stopped"], "another task", "engineer")
    waiting = await page(state="waiting")
    assert _titles(waiting) == ["stopped", "confirms", "asks"]
    assert waiting["threads"][0]["standing"] == "held"
    assert waiting["by_state"]["waiting"] == 3
    await runs.take_out((await threads.runs(ids["stopped"]))[-1].id)
    assert _titles(await page(state="waiting")) == ["confirms", "asks"]

    await threads.go_on(ids["fails"])
    await threads.go_on(ids["stopped"])
    stands = {one["title"]: one["standing"] for one in (await page())["threads"]}
    assert (stands["fails"], stands["stopped"]) == ("failed", "stopped")


async def test_filters_narrow_each_other_and_are_counted(
    page: Page, project: UUID, threads: Threads, database: Database
) -> None:
    for title in ("Count cars", "Count 100% of the lots", "Write"):
        await threads.open(project, title, None)
    async with database.transaction() as data:
        by = Author.COORDINATOR
        other = await open_thread(data, project, "Über counting", None, by)
    await threads.close(other.id)

    found = await page(title=" COUNT ")
    assert len(found["threads"]) == 3
    assert found["by_state"] | {"working": 0, "waiting": 0} == found["by_state"]
    assert (found["by_state"]["open"], found["by_state"]["closed"]) == (2, 1)
    assert found["by_opener"] == {"every": 3, "person": 2, "coordinator": 1}
    # A group of filters counts under the other one and not under itself.
    found = await page(title="count", state="open", opened_by="coordinator")
    assert found["threads"] == []
    assert found["by_opener"] == {"every": 2, "person": 2, "coordinator": 0}
    assert (found["by_state"]["every"], found["by_state"]["closed"]) == (1, 1)
    # A sign that the database reads as a pattern is a letter as any other.
    assert _titles(await page(title="0%")) == ["Count 100% of the lots"]
    assert _titles(await page(title="_")) == []
    assert _titles(await page(title="über")) == ["Über counting"]


async def test_a_page_shows_the_branch_with_the_work(
    page: Page, project: UUID, threads: Threads, database: Database
) -> None:
    thread = await threads.open(project, "Count cars", None)
    run_id = await threads.enter(thread.id, "a task")
    assert (await page())["threads"][0]["work_branch"] is None
    async with database.transaction() as data:
        await data.runs.set_branch(run_id, "of-the-run", "0" * 40)
    assert (await page())["threads"][0]["work_branch"] == "of-the-run"
    async with database.transaction() as data:
        await data.threads.set_branch(thread.id, "of-the-thread")
    assert (await page())["threads"][0]["work_branch"] == "of-the-thread"


async def test_what_a_page_refuses(
    api: AsyncClient, project: UUID, projects: Projects, threads: Threads
) -> None:
    url = f"/api/projects/{project}/threads/page"
    assert (await api.get(f"/api/projects/{uuid4()}/threads/page")).status_code == 404
    elsewhere = await threads.open((await projects.enter("other")).id, "A", None)
    for after in (uuid4(), elsewhere.id):
        answer = await api.get(url, params={"after": str(after)})
        assert answer.status_code == 404
    for wrong in (
        {"state": "new"},
        {"opened_by": "server"},
        {"most": 0},
        {"most": 101},
    ):
        assert (await api.get(url, params=wrong)).status_code == 422
