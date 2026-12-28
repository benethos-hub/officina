"""The API shows the stored runs and their events."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from agent_xt_common.events import Event
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.runs import Runs
from agent_xt_server.web.app import create_app, describe

DESCRIPTION = Path(__file__).resolve().parent.parent / "openapi.json"


@pytest.fixture
async def api(runs: Runs) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app(runs, Live(runs)))
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        yield client


async def test_the_runs_are_listed_newest_first(api: AsyncClient, runs: Runs) -> None:
    assert (await api.get("/api/runs")).json() == []
    first = await runs.open_run("first")
    second = await runs.open_run("second")
    listed = (await api.get("/api/runs")).json()
    assert [(run["id"], run["task"], run["state"]) for run in listed] == [
        (str(second), "second", "opened"),
        (str(first), "first", "opened"),
    ]


async def test_one_run_is_read(api: AsyncClient, runs: Runs) -> None:
    run_id = await runs.open_run("a task")
    answer = await api.get(f"/api/runs/{run_id}")
    assert answer.json()["task"] == "a task"


async def test_the_events_carry_their_position(
    api: AsyncClient, runs: Runs, make_event: Callable[..., Event]
) -> None:
    run_id = await runs.open_run("a task")
    kinds = ["agent_started", "model_requested", "agent_finished"]
    events = [make_event(run_id, seq, kind) for seq, kind in enumerate(kinds, 1)]
    positions = [await runs.add_event(event) for event in events]

    url = f"/api/runs/{run_id}/events"
    every = (await api.get(url)).json()
    assert [event["position"] for event in every] == positions
    assert every[0] == {
        **events[0].model_dump(mode="json"),
        "position": positions[0],
    }
    one = await api.get(url, params={"after": positions[0], "limit": 1})
    assert one.json() == every[1:2]


async def test_an_unknown_run_is_not_found(api: AsyncClient) -> None:
    for url in (f"/api/runs/{uuid4()}", f"/api/runs/{uuid4()}/events"):
        assert (await api.get(url)).status_code == 404


@pytest.mark.parametrize("query", [{"after": -1}, {"limit": 0}, {"limit": 1001}])
async def test_a_query_out_of_range_is_refused(
    query: dict[str, int], api: AsyncClient, runs: Runs
) -> None:
    run_id = await runs.open_run("a task")
    answer = await api.get(f"/api/runs/{run_id}/events", params=query)
    assert answer.status_code == 422


async def test_the_server_answers_under_its_own_names_only(api: AsyncClient) -> None:
    for host, status in (("localhost:8400", 200), ("other.example", 400)):
        answer = await api.get("/api/runs", headers={"Host": host})
        assert answer.status_code == status


def test_the_description_that_is_checked_in_matches_the_code() -> None:
    checked_in = json.loads(DESCRIPTION.read_text(encoding="utf-8"))
    assert checked_in == describe(), "run packages/server/scripts/write_openapi.py"
