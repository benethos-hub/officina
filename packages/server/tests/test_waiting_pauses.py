"""A pause that waits for a person is in a list, and one request ends all of them."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.states import AgentState
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads

Work = Callable[[UUID], Awaitable[Any]]
Begin = Callable[[str, str], Awaitable[Any]]
PATH = "/api/waiting/pauses"


@pytest.fixture
def begin(projects: Projects, threads: Threads, work: Work) -> Begin:
    """Begin a run in a new thread of a project."""
    known: dict[str, UUID] = {}

    async def begin(project: str, title: str) -> Any:
        if project not in known:
            known[project] = (await projects.enter(project, notices=False)).id
        thread = await threads.open(known[project], title, None)
        return await work(await threads.enter(thread.id, f"{title}.", "engineer"))

    return begin


async def _read(api: AsyncClient, path: str, **query: str) -> Any:
    answer = await api.get(path, params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_the_pauses_of_all_runs_that_wait_for_a_person_are_listed(
    api: AsyncClient, begin: Begin
) -> None:
    spent, refused = await begin("parking", "Count"), await begin("trains", "Look")
    away = await begin("parking", "Wait")
    assert await _read(api, PATH) == []
    await spent.pause(reason="money")
    await refused.pause(reason="key")
    # It goes on by itself, so nobody has to do anything.
    await away.pause()

    first, second = await _read(api, PATH)
    (agent,) = await spent.agents()
    thread = first.pop("thread_id")
    project = first.pop("project_id")
    assert first.pop("since")[:19] == agent.paused_since.isoformat()[:19]
    assert first == {
        "agent_id": str(spent.root),
        "agent": "engineer",
        "pause_reason": "money",
        "run_id": str(spent.run_id),
        "task": "Count.",
        "place": 1,
        "thread": "Count",
        "project": "parking",
    }
    assert (second["agent_id"], second["pause_reason"]) == (str(refused.root), "key")
    assert [one["thread_id"] for one in await _read(api, PATH, project=project)] == [
        thread
    ]
    # It is no question and no command.
    assert await _read(api, "/api/waiting") == []


async def test_a_project_and_a_thread_need_a_person_during_such_a_pause(
    api: AsyncClient, begin: Begin
) -> None:
    spent, _ = await begin("parking", "Count"), await begin("parking", "Work")
    await (await begin("trains", "Wait")).pause()
    await spent.pause(reason="money")

    listed = (await _read(api, "/api/overview/projects"))["projects"]
    parking, trains = listed
    assert (parking["standing"], trains["standing"]) == ("needs_person", "working")
    assert (parking["pauses_waiting"], parking["threads_waiting"]) == (1, 1)
    assert (parking["questions_waiting"], parking["commands_waiting"]) == (0, 0)
    assert (trains["pauses_waiting"], trains["threads_waiting"]) == (0, 0)

    path = f"/api/projects/{parking['id']}/threads/page"
    page = await _read(api, path)
    found = {one["title"]: one for one in page["threads"]}
    assert {title: one["standing"] for title, one in found.items()} == {
        "Count": "asks",
        "Work": "working",
    }
    assert found["Count"]["pauses_waiting"] == 1
    assert page["by_state"]["waiting"] == 1
    (waits,) = (await _read(api, path, state="waiting"))["threads"]
    assert waits["title"] == "Count"


async def test_one_request_ends_every_pause_of_a_reason(
    api: AsyncClient, begin: Begin, signed_in: Any
) -> None:
    spent = [await begin("parking", "Count"), await begin("trains", "Look")]
    refused = await begin("parking", "Ask")
    for one in spent:
        await one.pause(reason="money")
    await refused.pause(reason="key")
    answer = await api.post("/api/agents/go-on", json={"reason": "money"})
    assert answer.status_code == 204
    for one in spent:
        (agent,) = await one.agents()
        assert agent.state == AgentState.READY
        assert agent.went_on_by_id == signed_in.user_id
    assert await refused.state() == AgentState.PAUSED
    assert [one["pause_reason"] for one in await _read(api, PATH)] == ["key"]
    # Nobody is paused for it any more, and that is no error.
    again = await api.post("/api/agents/go-on", json={"reason": "money"})
    assert again.status_code == 204
    wrong = await api.post("/api/agents/go-on", json={"reason": "tired"})
    assert wrong.status_code == 422
