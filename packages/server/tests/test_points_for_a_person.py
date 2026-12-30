"""A person reads the points of a run and what was done with each."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.messaging.memory import (
    ChangePoint,
    LeavePoints,
    PointKind,
    TakeBackPoint,
    TakeInPoint,
)
from agent_xt_server.domain.catalog import Catalog


@pytest.fixture
def catalog(memory_types: list[AgentType]) -> Catalog:
    return Catalog(memory_types)


async def _points(api: AsyncClient, marking: Any) -> dict[int, dict[str, Any]]:
    (one, *_) = await marking.family.agents()
    answer = await api.get(f"/api/runs/{one.run_id}/points")
    assert answer.status_code == 200
    return {point["id"]: point for point in answer.json()}


async def test_a_person_sees_what_became_of_each_point(
    marking: Any, api: AsyncClient
) -> None:
    child = await marking.spawn("all")
    beside = await marking.spawn("all")
    taken, left, open_one = [await marking.mark(child) for _ in range(3)]
    note = await marking.mark(beside, point_kind=PointKind.NOTE)
    gone = await marking.mark(beside)
    changed = await marking.mark(beside)
    await marking.told(TakeBackPoint(point=gone, reason="Wrong."), beside)
    new_words = ChangePoint(
        point=changed, text="It is cut.", reason=None, evidence=None
    )
    await marking.told(new_words, beside)
    at_work = await _points(api, marking)
    assert {one["above"] for one in at_work.values()} == {None}

    await marking.family.finish(child)
    await marking.family.finish(beside)
    take = TakeInPoint(point=taken, text="Up.", reason="Needed.", replaces=None)
    await marking.told(take)
    await marking.told(LeavePoints(points=(left,), reason="Known."))
    points = await _points(api, marking)
    (entry,) = set(points) - set(at_work)
    assert {number: one["above"] for number, one in points.items()} == {
        taken: "taken_in",
        left: "left",
        open_one: "undecided",
        note: None,
        gone: None,
        changed: "undecided",
        entry: None,
    }
    assert points[taken]["taken_in_as"] == entry
    marked, step = points[left]["steps"]
    assert (marked["what"], marked["words_before"]) == ("marked", None)
    assert (step["what"], step["by"], step["reason"]) == ("left", "agent", "Known.")
    assert step["agent"]["id"] == str(marking.root)
    assert (step["agent"]["place"], step["agent"]["thread"]) == (1, "Fees")
    *_, reworded = points[changed]["steps"]
    assert reworded["words_before"] == "The fee is rounded up."
    assert points[gone]["state"] == "taken_back"

    answer = await api.get(f"/api/points/{entry}")
    whole = answer.json()
    assert (whole["text"], whole["made_from"]) == ("Up.", taken)
    assert whole["found_by"]["id"] == points[taken]["agent"]["id"] == str(child)
    (original,) = whole["originals"]
    assert original == points[taken]
    assert original["steps"][-1]["decision"] == whole["steps"][0]["decision"]


async def test_what_does_not_exist_is_not_found(api: AsyncClient) -> None:
    assert (await api.get(f"/api/runs/{uuid4()}/points")).status_code == 404
    assert (await api.get(f"/api/threads/{uuid4()}/points")).status_code == 404
    assert (await api.get("/api/points/7")).status_code == 404
    assert (await api.get("/api/points/0")).status_code == 422
    assert (await api.get(f"/api/points/{2**63}")).status_code == 422
