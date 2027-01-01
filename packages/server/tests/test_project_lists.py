"""The list of projects says how each one stands."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.tree import AskVerdict
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.tree.verdicts import Verdicts

Work = Callable[[UUID], Awaitable[Any]]
List = Callable[..., Awaitable[dict[str, Any]]]


@pytest.fixture
def listed(api: AsyncClient) -> List:
    async def listed(**query: str) -> dict[str, Any]:
        answer = await api.get("/api/overview/projects", params=query)
        assert answer.status_code == 200
        return dict(answer.json())

    return listed


def _names(found: dict[str, Any]) -> list[str]:
    return [one["name"] for one in found["projects"]]


async def test_each_project_says_how_it_stands(
    listed: List,
    api: AsyncClient,
    projects: Projects,
    threads: Threads,
    verdicts: Verdicts,
    work: Work,
) -> None:
    ids = {
        # A coordinator would take a question or the end of a run as its next task and
        # work at it.
        name: (await projects.enter(name, questions="manual", notices=False)).id
        for name in ("asks", "works", "rests", "ended", "kept", "held", "stops")
    }
    await projects.archive(ids["kept"])

    async def begin(name: str) -> Any:
        thread = await threads.open(ids[name], "Count", None)
        return await work(await threads.enter(thread.id, "a task", "engineer"))

    asks, confirms = await begin("asks"), await begin("asks")
    await asks.ask(asks.root)
    await asks.wait("ask")
    for call_id in ("a", "b"):
        call = confirms._call(confirms.root, call_id, 2)
        await verdicts.ask(AskVerdict(**call, command="make", reason="Why?"))
    await confirms.wait("a", "b")
    works = await begin("works")
    await threads.enter((await threads.of_project(ids["works"]))[0].id, "another")
    ended = await begin("ended")
    await ended.finish(ended.root)
    # The first has a run behind the one that failed, and the second has none.
    for name in ("held", "stops"):
        failed = await begin(name)
        if name == "held":
            thread, _ = await threads.of_project(ids[name])
            await threads.enter(thread.id, "another", "engineer")
        await failed.fail(failed.root)

    whole = await listed()
    assert _names(whole) == ["asks", "ended", "held", "rests", "stops", "works"]
    found = {one["name"]: one for one in whole["projects"]}
    stands = {name: one["standing"] for name, one in found.items()}
    assert stands["asks"] == "needs_person"
    assert (stands["works"], stands["rests"]) == ("working", "at_rest")
    assert (stands["held"], stands["stops"]) == ("needs_person", "at_rest")
    counts = (
        "questions_waiting",
        "commands_waiting",
        "lines_waiting",
        "results_waiting",
        "threads_waiting",
        "points_waiting",
    )
    assert [found["held"][one] for one in counts] == [0, 0, 1, 0, 1, 0]
    assert [found["stops"][one] for one in counts] == [0, 0, 0, 0, 0, 0]
    one = found["asks"]
    assert (
        one["questions_waiting"],
        one["commands_waiting"],
        one["threads_waiting"],
    ) == (1, 2, 2)
    assert (one["runs_working"], one["threads_working"]) == (2, 2)
    # The run that waits in the line is not at work.
    assert found["works"]["runs_working"] == 1
    assert found["rests"]["last_run_at"] is None
    assert found["ended"]["last_run_at"] is not None
    # All the rest is what the other list says.
    plain = (await api.get("/api/projects")).json()
    assert [one | found[one["name"]] for one in plain] == whole["projects"]

    assert _names(await listed(state="needs_person")) == ["asks", "held"]
    assert "asks" in _names(await listed(state="working"))
    assert "rests" in _names(await listed(state="at_rest"))
    (kept,) = (await listed(state="archived"))["projects"]
    assert (kept["name"], kept["standing"]) == ("kept", "archived")
    for state, count in whole["by_state"].items():
        shown = await listed(**({} if state == "every" else {"state": state}))
        assert len(shown["projects"]) == count
    assert works.root


async def test_a_text_is_found_in_the_name_and_in_the_description(
    listed: List, projects: Projects
) -> None:
    await projects.enter("parking", description="Fees of a car park")
    await projects.enter("invoices", description="For the accountant, 100%")
    assert _names(await listed(text=" PARK")) == ["parking"]
    assert _names(await listed(text="account")) == ["invoices"]
    assert _names(await listed(text="0%")) == ["invoices"]
    found = await listed(text="car", state="archived")
    assert found["projects"] == []
    assert found["by_state"] == {
        "every": 1,
        "needs_person": 0,
        "working": 0,
        "at_rest": 1,
        "archived": 0,
    }


async def test_a_state_that_no_project_has_is_refused(api: AsyncClient) -> None:
    answer = await api.get("/api/overview/projects", params={"state": "new"})
    assert answer.status_code == 422
