"""A run hands the points of its first agent on, and the next run reads them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.memory import (
    FindingOutcome,
    ListPoints,
    PointKind,
    ReadPoint,
    SetOutcome,
    TakeInPoint,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs

FINDING = PointKind.FINDING
OF_THREAD = ListPoints(level="thread", point_kind=None, after=None)


@pytest.fixture
def catalog(memory_types: list[AgentType]) -> Catalog:
    return Catalog(memory_types)


@pytest.fixture
def thread_of(database: Database) -> Callable[[Any], Any]:
    async def thread_of(marking: Any) -> UUID:
        async with database.transaction() as data:
            run = await data.runs.one(marking.family.run_id)
        assert run is not None
        assert run.thread_id is not None
        return run.thread_id

    return thread_of


async def _of_thread(api: AsyncClient, thread_id: UUID) -> list[dict[str, Any]]:
    answer = await api.get(f"/api/threads/{thread_id}/points")
    assert answer.status_code == 200
    return list(answer.json())


async def test_the_first_agent_leaves_its_points_to_the_thread(
    marking: Any, thread_of: Callable[[Any], Any], api: AsyncClient
) -> None:
    child = await marking.spawn("all")
    texts = ("Mended.", "Taste.", "Open.")
    found = [await marking.mark(child, point_kind=FINDING, text=text) for text in texts]
    own = await marking.mark(text="My own.")
    note = await marking.old_note()
    await marking.family.finish(child)
    for number, outcome in zip(found, ("settled", "dropped"), strict=False):
        sets = SetOutcome(
            point=number, outcome=FindingOutcome(outcome), reason="Looked."
        )
        await marking.told(sets)
    beside = await marking.spawn("all")
    await marking.mark(beside, text="Not decided.")
    await marking.family.finish(beside)
    take = TakeInPoint(point=found[2], text=None, reason="", replaces=None)
    await marking.told(take)
    thread_id = await thread_of(marking)
    assert await _of_thread(api, thread_id) == []

    await marking.family.finish(marking.root)
    points = await _of_thread(api, thread_id)
    assert [one["text"] for one in points] == ["My own.", "Taste.", "Open."]
    mine, taste, _ = points
    assert (mine["level"], mine["agent"], mine["made_from"]) == ("thread", None, own)
    assert mine["found_by"]["id"] == str(marking.root)
    assert (taste["outcome"], taste["outcome_reason"]) == ("dropped", "Looked.")
    assert taste["found_by"]["id"] == str(child)
    steps = [step for one in points for step in one["steps"]]
    assert {(one["what"], one["by"]) for one in steps} == {("handed_on", "server")}
    assert {one["run_id"] for one in steps} == {str(marking.family.run_id)}
    assert len({one["decision"] for one in steps}) == 1
    answer = await api.get(f"/api/runs/{marking.family.run_id}/points")
    of_run = {one["id"]: one for one in answer.json()}
    assert (of_run[own]["above"], of_run[note]["above"]) == ("handed_on", None)
    assert of_run[own]["taken_in_as"] == mine["id"]


@pytest.mark.parametrize("how", ["failed", "stopped"])
async def test_a_run_that_did_not_finish_leaves_its_points_too(
    how: str,
    marking: Any,
    thread_of: Callable[[Any], Any],
    runs: Runs,
    api: AsyncClient,
) -> None:
    await marking.mark()
    if how == "failed":
        await marking.family.fail(marking.root)
    else:
        await runs.stop(marking.family.run_id)
        # A second word to stop it adds nothing.
        await runs.stop(marking.family.run_id)
    (point,) = await _of_thread(api, await thread_of(marking))
    assert point["text"] == "The fee is rounded up."


async def test_the_next_run_reads_the_points_and_corrects_one(
    marking: Any,
    marking_of: Callable[[Any], Any],
    thread_of: Callable[[Any], Any],
    threads: Threads,
    work: Any,
    api: AsyncClient,
) -> None:
    child = await marking.spawn("all")
    original = await marking.mark(child, text="There are two gates.")
    await marking.family.finish(child)
    take = TakeInPoint(point=original, text="Two gates.", reason="", replaces=None)
    await marking.told(take)
    await marking.family.finish(marking.root)
    thread_id = await thread_of(marking)
    (first,) = await _of_thread(api, thread_id)

    later = marking_of(await work(await threads.enter(thread_id, "more")))
    below = await later.spawn("all")
    assert "Two gates." in await later.told(OF_THREAD, below)
    # The references lead down to the agent of the run before.
    whole = await later.told(ReadPoint(point=original), below)
    assert "There are two gates." in whole
    right = await later.mark(below, text="Three gates.", corrects=first["id"])
    await later.family.finish(below)
    await later.told(TakeInPoint(point=right, text=None, reason="", replaces=None))
    assert "Two gates." in await later.told(OF_THREAD)
    await later.family.finish(later.root)

    old, new = await _of_thread(api, thread_id)
    assert (old["state"], old["replaced_by"]) == ("out_of_date", new["id"])
    assert (new["text"], new["corrects"]) == ("Three gates.", None)
    assert old["steps"][-1]["what"] == "replaced"
    assert old["steps"][-1]["decision"] == new["steps"][0]["decision"]
    last = marking_of(await work(await threads.enter(thread_id, "again")))
    listed = await last.told(OF_THREAD)
    assert "Three gates." in listed
    assert "Two gates." not in listed


def _outcome(number: int, outcome: str, reason: str = "Looked.") -> SetOutcome:
    return SetOutcome(point=number, outcome=FindingOutcome(outcome), reason=reason)


async def test_a_later_run_says_what_became_of_a_finding(
    marking: Any,
    marking_of: Callable[[Any], Any],
    thread_of: Callable[[Any], Any],
    threads: Threads,
    work: Any,
    api: AsyncClient,
) -> None:
    thread_id = await thread_of(marking)
    child = await marking.spawn("all")
    texts = ("The command fails.", "Ugly names.", "Slow.")
    found = [await marking.mark(child, point_kind=FINDING, text=text) for text in texts]
    await marking.mark(text="Two gates.")
    await marking.family.finish(child)
    for number in found:
        take = TakeInPoint(point=number, text=None, reason="", replaces=None)
        await marking.told(take)
    await marking.family.finish(marking.root)
    points = {one["text"]: one["id"] for one in await _of_thread(api, thread_id)}

    family = await work(await threads.enter(thread_id, "Mend it."))
    later = marking_of(family)
    below = await later.spawn("all")
    fails, ugly = points["The command fails."], points["Ugly names."]
    # Only the first agent has the whole task of the run.
    assert await later.refused(_outcome(fails, "settled"), below) == (
        f"No agent below you hands you a point {fails}."
    )
    assert await later.refused(_outcome(points["Two gates."], "settled")) == (
        f"Point {points['Two gates.']} is no finding."
    )
    assert await later.refused(_outcome(ugly, "dropped", " ")) == (
        "Say why the finding is dropped."
    )
    said = await later.told(_outcome(fails, "settled", "The README is right now."))
    assert said == f"Point {fails} is settled."
    await later.told(_outcome(ugly, "dropped"))
    after = {one["id"]: one for one in await _of_thread(api, thread_id)}
    assert (after[fails]["outcome"], after[fails]["state"]) == ("settled", "in_use")
    assert after[fails]["outcome_reason"] == "The README is right now."
    step = after[fails]["steps"][-1]
    assert (step["what"], step["by"]) == ("outcome_set", "agent")
    assert after[ugly]["outcome"] == "dropped"
    await later.family.finish(later.root)

    # The next run is not told of what is mended.
    last = await work(await threads.enter(thread_id, "More."))
    told = (await last.begin(last.root)).from_memory
    assert "Ugly names." in told
    assert "Slow." in told
    assert "The command fails." not in told


async def test_a_run_without_a_thread_keeps_its_points(
    family: Any, marking_of: Callable[[Any], Any], api: AsyncClient
) -> None:
    alone = marking_of(family)
    number = await alone.mark()
    await family.finish(family.root)
    point = (await api.get(f"/api/points/{number}")).json()
    assert (point["above"], point["taken_in_as"]) == (None, None)
