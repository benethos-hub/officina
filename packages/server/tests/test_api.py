"""The API shows the stored runs and their events."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.events import Event
from benethos_officina_common.messaging.tree import Question, SendMessage
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.web.app import describe

BeginRun = Callable[..., Awaitable[UUID]]
DESCRIPTION = Path(__file__).resolve().parent.parent / "openapi.json"


async def test_the_runs_are_listed_newest_first(
    api: AsyncClient, begin_run: BeginRun
) -> None:
    assert (await api.get("/api/runs")).json() == []
    first = await begin_run("first")
    second = await begin_run("second")
    listed = (await api.get("/api/runs")).json()
    assert [(run["id"], run["task"], run["state"]) for run in listed] == [
        (str(second), "second", "opened"),
        (str(first), "first", "opened"),
    ]


async def test_one_run_is_read(api: AsyncClient, begin_run: BeginRun) -> None:
    run_id = await begin_run("a task")
    answer = await api.get(f"/api/runs/{run_id}")
    assert answer.json()["task"] == "a task"


async def test_a_run_is_started_and_its_agent_is_read(
    api: AsyncClient, line: str
) -> None:
    answer = await api.post(line, json={"task": "Read a file."})
    assert answer.status_code == 201
    run = answer.json()
    assert (run["task"], run["state"]) == ("Read a file.", "opened")
    assert (await api.get(f"/api/runs/{run['id']}")).json() == run
    (agent,) = (await api.get(f"/api/runs/{run['id']}/agents")).json()
    assert (agent["type"], agent["model"]) == ("dispatcher", "default")
    assert (agent["state"], agent["turn"], agent["parent_id"]) == ("ready", 0, None)
    assert (agent["input_tokens"], agent["output_tokens"]) == (0, 0)


async def test_a_run_can_begin_with_another_type(api: AsyncClient, line: str) -> None:
    body = {"task": "Read a file.", "type": "helper"}
    run = (await api.post(line, json=body)).json()
    (agent,) = (await api.get(f"/api/runs/{run['id']}/agents")).json()
    assert agent["type"] == "helper"


@pytest.mark.parametrize(
    "body",
    [{}, {"task": ""}, {"task": " \n"}, {"task": "a" * 16_001}, {"task": "a\0"}]
    + [{"task": "a", "more": 1}, {"task": "a", "type": "writer"}]
    # This one works in the copy of a parent, and a first agent has none.
    + [{"task": "a", "type": "change-reviewer"}],
    ids=["none", "empty", "blank", "long", "null", "more", "type", "no copy"],
)
async def test_a_task_that_does_not_fit_starts_nothing(
    body: dict[str, object], api: AsyncClient, line: str
) -> None:
    assert (await api.post(line, json=body)).status_code == 422
    assert (await api.get("/api/runs")).json() == []


@pytest.mark.parametrize("kind", ["chat-partner", "directory-writer"])
async def test_an_agent_with_a_place_of_its_own_starts_in_no_thread(
    kind: str, api: AsyncClient, line: str
) -> None:
    refused = await api.post(line, json={"task": "a", "type": kind})
    assert refused.status_code == 422
    assert "does not work in a thread" in refused.json()["detail"]
    assert (await api.get("/api/runs")).json() == []


async def test_the_page_of_another_site_starts_no_run(
    api: AsyncClient, line: str
) -> None:
    for origin, status in (
        ("https://other.example", 403),
        ("null", 403),
        ("http://127.0.0.1", 201),
    ):
        answer = await api.post(
            line, json={"task": "a task"}, headers={"Origin": origin}
        )
        assert answer.status_code == status, origin
    assert len((await api.get("/api/runs")).json()) == 1


async def test_a_run_is_stopped(api: AsyncClient, begin_run: BeginRun) -> None:
    url = f"/api/runs/{await begin_run('a task')}/stop"
    other = {"Origin": "https://other.example"}
    assert (await api.post(url, headers=other)).status_code == 403
    answer = await api.post(url)
    assert (answer.status_code, answer.json()["state"]) == (200, "stopped")
    assert (await api.post(url)).json()["state"] == "stopped"
    assert (await api.post(f"/api/runs/{uuid4()}/stop")).status_code == 404


async def test_a_person_answers_the_question_of_a_root(
    api: AsyncClient,
    working: Callable[..., Awaitable[UUID]],
    stored_runs: StoredRuns,
    messages: Messages,
) -> None:
    run_id = await working()
    (root,) = await stored_runs.agents(run_id)
    url = f"/api/agents/{root.id}/answer"
    body = {"answer": "The second one."}
    assert (await api.post(url, json=body)).status_code == 409
    await messages.send(
        SendMessage(
            agent_id=root.id,
            turn=1,
            step=2,
            call_id="a",
            message=Question(text="Which one?", tried="I read both."),
        )
    )
    (agent,) = (await api.get(f"/api/runs/{run_id}/agents")).json()
    assert agent["question"] == "Which one?\n\nTried so far:\nI read both."

    other = {"Origin": "https://other.example"}
    assert (await api.post(url, json=body, headers=other)).status_code == 403
    assert (await api.post(url, json={"answer": " "})).status_code == 422
    answered = await api.post(url, json=body)
    assert (answered.status_code, answered.content) == (204, b"")
    (agent,) = (await api.get(f"/api/runs/{run_id}/agents")).json()
    assert agent["question"] is None
    assert (await api.post(url, json=body)).status_code == 409


async def test_an_unknown_agent_takes_no_answer(api: AsyncClient) -> None:
    url = f"/api/agents/{uuid4()}/answer"
    assert (await api.post(url, json={"answer": "yes"})).status_code == 404


async def test_the_events_carry_their_position(
    api: AsyncClient,
    working: Callable[..., Awaitable[UUID]],
    events: Events,
    stored_runs: StoredRuns,
    make_event: Callable[..., Event],
) -> None:
    run_id = await working()
    kinds = ["agent_started", "model_requested", "agent_finished"]
    for seq, kind in enumerate(kinds, 1):
        await events.take(make_event(run_id, seq, kind))
    stored = await stored_runs.events(run_id, after=0, limit=10)

    url = f"/api/runs/{run_id}/events"
    every = (await api.get(url)).json()
    assert every == [
        {**one.event.model_dump(mode="json"), "position": one.position}
        for one in stored
    ]
    assert [event["kind"] for event in every] == kinds
    one = await api.get(url, params={"after": every[0]["position"], "limit": 1})
    assert one.json() == every[1:2]


async def test_an_unknown_run_is_not_found(api: AsyncClient) -> None:
    for end in ("", "/agents", "/events"):
        assert (await api.get(f"/api/runs/{uuid4()}{end}")).status_code == 404


@pytest.mark.parametrize("query", [{"after": -1}, {"limit": 0}, {"limit": 1001}])
async def test_a_query_out_of_range_is_refused(
    query: dict[str, int], api: AsyncClient, begin_run: BeginRun
) -> None:
    run_id = await begin_run("a task")
    answer = await api.get(f"/api/runs/{run_id}/events", params=query)
    assert answer.status_code == 422


async def test_the_server_answers_under_its_own_names_only(api: AsyncClient) -> None:
    for host, status in (("localhost:8400", 200), ("other.example", 400)):
        answer = await api.get("/api/runs", headers={"Host": host})
        assert answer.status_code == status


def test_the_description_that_is_checked_in_matches_the_code() -> None:
    checked_in = json.loads(DESCRIPTION.read_text(encoding="utf-8"))
    assert checked_in == describe(), "run packages/server/scripts/write_openapi.py"
