"""A taken result that did not arrive waits for a person."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messaging.requests_to_merge import Missing, Requested
from benethos_officina_common.messaging.turns import BroughtIn
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.runs.live import Change, Changes, Live
from given_messages import usual

ONE = "0a" * 20
REMOTE = "https://git.example/team/parking.git"
PAGE = "https://git.example/team/parking/pulls/7"
YardOf = Callable[..., Awaitable[Any]]


@pytest.fixture
def catalog() -> Catalog:
    """The types of the repository. None of them brings a result and the start together.

    So a result stays beside a start that moved on, and nobody is at it.
    """
    known = read_catalog(Path(__file__).resolve().parents[3] / "config")
    workflows = [one for one in known.workflows if one.name != "bring-together"]
    return Catalog(known.types, workflows, known.checks)


@pytest.fixture
async def with_server(yard_of: YardOf) -> Any:
    """A project whose results become requests to merge."""
    fields = {"repository": "parking", "remote": REMOTE, "git_server": "forgejo"}
    return await yard_of(notices=False, **fields)


@pytest.fixture
async def at_home(yard_of: YardOf) -> Any:
    """A project whose results move the branch that threads start from."""
    return await yard_of(notices=False, makes_repository=True)


async def _waiting(yard: Any, **query: str) -> list[dict[str, Any]]:
    answer = await yard.api.get("/api/waiting/results", params=query)
    assert answer.status_code == 200
    return list(answer.json())


async def _taken(
    yard: Any, title: str = "Count cars", commit: str | None = ONE
) -> UUID:
    thread: UUID = await yard.thread(title)
    await yard.run(thread, commit)
    await yard.close(thread)
    return thread


async def _no_request(
    yard: Any, thread: UUID, missing: Missing = "remote_silent"
) -> None:
    """Let the run that is to make the request end without one."""
    outcome = Requested(commit=None, number=None, address=None, missing=missing)
    await yard.end(await yard.begin_last(thread), None, outcome, "It did not work.")


async def _bring_in(yard: Any, results: Results, state: str) -> None:
    """Let a worker answer to the only task to bring a result in."""
    (task,) = await yard.handed_out()
    fields = {"task": task.id, "state": state, "branch": "main"}
    await results.brought_in(BroughtIn.model_validate(usual(BroughtIn) | fields))


async def _ask_again(yard: Any, thread: UUID) -> None:
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.status_code == 200, answer.text


async def _leave(yard: Any, thread: UUID) -> Any:
    return await yard.api.post(f"/api/threads/{thread}/leave-result")


async def _change(yard: Any, **fields: Any) -> None:
    url = f"/api/projects/{yard.project_id}"
    assert (await yard.api.patch(url, json=fields)).status_code == 200


async def test_a_result_without_its_request_waits_until_somebody_asks_again(
    with_server: Any, projects: Projects
) -> None:
    thread = await _taken(with_server)
    assert await _waiting(with_server) == [], "an agent is at it"
    await _no_request(with_server, thread)
    (one,) = await _waiting(with_server)
    since = datetime.fromisoformat(one.pop("since"))
    assert one == {
        "thread_id": str(thread),
        "thread": "Count cars",
        "project_id": str(with_server.project_id),
        "project": "parking",
        "result_state": "not_requested",
        "reason": "remote_silent",
        "said": "It did not work.",
        "checked_in": None,
        "moves_work": True,
        "git_server": "forgejo",
    }
    # One project can be asked for alone.
    other = await projects.enter("trains", None)
    assert await _waiting(with_server, project=str(other.id)) == []
    assert len(await _waiting(with_server, project=str(with_server.project_id))) == 1

    await _ask_again(with_server, thread)
    assert await _waiting(with_server) == []
    await _no_request(with_server, thread, "no_request")
    (again,) = await _waiting(with_server)
    assert again["reason"] == "no_request"
    assert datetime.fromisoformat(again["since"]) > since


async def test_the_oldest_one_comes_first(with_server: Any) -> None:
    threads = [await _taken(with_server, title) for title in ("One", "Two")]
    for thread in reversed(threads):
        await _no_request(with_server, thread)
    assert [one["thread"] for one in await _waiting(with_server)] == ["One", "Two"]
    # Whoever was asked for again waits since then.
    await _ask_again(with_server, threads[0])
    await _no_request(with_server, threads[0])
    assert [one["thread"] for one in await _waiting(with_server)] == ["Two", "One"]


async def test_a_result_that_is_left_on_its_branch_waits_no_more(
    with_server: Any,
) -> None:
    thread = await _taken(with_server)
    await _no_request(with_server, thread)
    before = await with_server.result(thread)
    assert before["taken"]
    assert before["confirmed_by_user"] is not None
    left = await _leave(with_server, thread)
    assert left.status_code == 200, left.text
    assert left.json()["state"] == "closed"
    # It stays taken, and nothing of the attempt is left.
    gone = {"state": "not_asked", "reason": None, "said": None, "start_branch": None}
    assert left.json()["result"] == before | gone
    assert await _waiting(with_server) == []
    # Who comes second is told that there is nothing to leave.
    assert (await _leave(with_server, thread)).status_code == 409

    # It can go to the Git server all the same.
    await _ask_again(with_server, thread)
    assert (await with_server.result(thread))["state"] == "requesting"
    changes = f"/api/projects/{with_server.project_id}/changes"
    steps = (await with_server.api.get(changes)).json()["steps"]
    acts = [(one["what"], one["about"]) for one in steps]
    assert acts[:2] == [
        ("result_asked_for", ["Count cars"]),
        ("result_left", ["Count cars"]),
    ]


async def test_a_result_that_is_left_stays_among_the_threads_outside(
    at_home: Any, results: Results
) -> None:
    thread = await _taken(at_home)
    await _bring_in(at_home, results, "in_use")
    assert (await _leave(at_home, thread)).status_code == 200
    assert await _waiting(at_home) == []
    path = f"/api/projects/{at_home.project_id}/threads/page"
    page = (await at_home.api.get(path, params={"state": "outside"})).json()
    assert [one["title"] for one in page["threads"]] == ["Count cars"]


async def test_only_a_result_that_waits_can_be_left(
    at_home: Any, results: Results
) -> None:
    still_open = await at_home.thread("Count bicycles")
    given_up = await at_home.thread("Count trains")
    await at_home.run(given_up, ONE)
    await at_home.close(given_up, take=False)
    under_way = await _taken(at_home)
    for thread in (still_open, given_up, under_way):
        refused = await _leave(at_home, thread)
        assert refused.status_code == 409
        assert "does not wait" in refused.json()["detail"]
    assert (await at_home.result(under_way))["state"] == "waiting"
    await _bring_in(at_home, results, "brought_in")
    assert (await _leave(at_home, under_way)).status_code == 409
    assert (await at_home.result(under_way))["state"] == "brought_in"


async def test_a_request_that_was_there_before_leaves_nothing_to_do(
    with_server: Any,
) -> None:
    thread = await _taken(with_server)
    there = Requested(commit=ONE, number=7, address=PAGE, missing="made_before")
    run = await with_server.begin_last(thread)
    await with_server.end(run, None, there, "It was there.")
    assert (await with_server.result(thread))["state"] == "not_requested"
    assert await _waiting(with_server) == []


@pytest.mark.parametrize(
    ("state", "reason"),
    [("in_use", None), ("failed", None), ("beside", "no_agent")],
)
async def test_a_result_that_did_not_come_into_the_start_waits(
    state: str, reason: str | None, at_home: Any, results: Results
) -> None:
    thread = await _taken(at_home)
    assert await _waiting(at_home) == [], "a worker is at it"
    await _bring_in(at_home, results, state)
    (one,) = await _waiting(at_home)
    found = (one["result_state"], one["reason"], one["git_server"])
    assert found == (state, reason, None)
    await _ask_again(at_home, thread)
    assert await _waiting(at_home) == []
    await _bring_in(at_home, results, "brought_in")
    assert await _waiting(at_home) == []


async def test_what_nobody_took_and_what_is_empty_does_not_wait(
    at_home: Any, results: Results
) -> None:
    given_up = await at_home.thread("Count bicycles")
    await at_home.run(given_up, ONE)
    await at_home.close(given_up, take=False)
    empty = await _taken(at_home, commit=None)
    assert (await at_home.result(empty))["state"] == "nothing"
    assert await _waiting(at_home) == []


async def test_a_result_counts_at_its_project_and_among_its_threads(
    with_server: Any,
) -> None:
    await _no_request(with_server, await _taken(with_server))
    await with_server.thread("Count bicycles")
    found = (await with_server.api.get("/api/overview/projects")).json()
    (project,) = found["projects"]
    numbers = ("results_waiting", "threads_waiting", "lines_waiting")
    assert [project[one] for one in numbers] == [1, 1, 0]
    assert project["standing"] == "needs_person"
    assert found["by_state"]["needs_person"] == 1

    path = f"/api/projects/{with_server.project_id}/threads/page"
    page = (await with_server.api.get(path, params={"state": "waiting"})).json()
    assert [one["title"] for one in page["threads"]] == ["Count cars"]
    assert (page["by_state"]["waiting"], page["by_state"]["every"]) == (1, 2)


async def test_no_result_waits_where_none_is_wanted(with_server: Any) -> None:
    await _no_request(with_server, await _taken(with_server))
    # Without the name of its product the server of the project gets nothing.
    await _change(with_server, git_server=None)
    assert await _waiting(with_server) == []
    await _change(with_server, git_server="github")
    (one,) = await _waiting(with_server)
    assert one["git_server"] == "github"
    url = f"/api/projects/{with_server.project_id}/archive"
    assert (await with_server.api.post(url)).status_code == 200
    assert await _waiting(with_server) == []


async def _hears_that_something_waits(changes: Changes) -> bool:
    """Take the changes that are there. Say whether one tells of what waits."""
    heard = False
    try:
        while True:
            async with asyncio.timeout(0.2):
                heard = await changes.next() == Change("waiting") or heard
    except TimeoutError:
        return heard


async def test_an_open_page_hears_of_each_result_that_comes_and_goes(
    with_server: Any, live: Live
) -> None:
    with live.changes() as changes:
        await changes.begin()
        thread = await _taken(with_server)
        assert not await _hears_that_something_waits(changes)
        await _no_request(with_server, thread)
        assert await _hears_that_something_waits(changes)
        await _ask_again(with_server, thread)
        assert await _hears_that_something_waits(changes)
        await _no_request(with_server, thread)
        assert await _hears_that_something_waits(changes)
        assert (await _leave(with_server, thread)).status_code == 200
        assert await _hears_that_something_waits(changes)
        await _ask_again(with_server, thread)
        await _no_request(with_server, thread)
        assert await _hears_that_something_waits(changes)
        # No run ends here. The project alone is another one.
        await _change(with_server, git_server=None)
        assert await _hears_that_something_waits(changes)
