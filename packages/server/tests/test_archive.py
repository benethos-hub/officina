"""A project goes into the archive and comes back."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.states import ThreadKind
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs
from given_runs import open_as_coordinator

URL = "/api/projects"
Work = Callable[[UUID], Awaitable[Any]]


async def _names(api: AsyncClient, **query: str) -> list[str]:
    return [one["name"] for one in (await api.get(URL, params=query)).json()]


async def test_an_archived_project_can_be_read_and_takes_no_task(
    api: AsyncClient,
    projects: Projects,
    threads: Threads,
    runs: Runs,
    work: Work,
    database: Database,
) -> None:
    project = await projects.enter("parking")
    await projects.enter("reading")
    thread = await open_as_coordinator(database, project.id, "Count")
    run_id = await threads.enter(thread, "a")
    family = await work(run_id)
    await family.finish(family.root)
    url = f"{URL}/{project.id}"

    # The end of the run began one of the console, which hears of it.
    refused = await api.post(f"{url}/archive")
    assert refused.status_code == 409
    assert refused.json()["detail"] == "The project has open work. Runs at work: 1."
    for run in await threads.runs(await _console(threads, project.id)):
        await runs.stop(run.id)

    archived = (await api.post(f"{url}/archive")).json()
    assert archived["archived_at"] is not None
    assert (await api.post(f"{url}/archive")).json() == archived
    assert await _names(api) == ["reading"]
    assert await _names(api, archived="true") == ["parking", "reading"]
    assert (await api.get(url)).json() == archived
    assert len((await api.get(f"{url}/threads")).json()) == 2
    assert (await api.get(f"/api/runs/{run_id}/events")).status_code == 200

    said = "The project is archived. It takes no task."
    for thread_id in (thread, await _console(threads, project.id)):
        answer = await api.post(f"/api/threads/{thread_id}/runs", json={"task": "b"})
        assert (answer.status_code, answer.json()["detail"]) == (409, said)
    answer = await api.post(f"{url}/threads", json={"title": "Other"})
    assert (answer.status_code, answer.json()["detail"]) == (409, said)
    message = await api.post(
        f"/api/agents/{family.root}/messages", json={"text": "Go on."}
    )
    assert message.status_code == 409

    back = (await api.post(f"{url}/take-back")).json()
    assert (back["archived_at"], back["name"]) == (None, "parking")
    answer = await api.post(f"/api/threads/{thread}/runs", json={"task": "b"})
    assert answer.status_code == 201


@pytest.mark.parametrize(
    "fields",
    [
        {"makes_repository": True},
        {
            "repository": "Parking",
            "remote": "https://git.example/team/parking",
            "git_server": "forgejo",
        },
    ],
    ids=["moves the branch", "asks for a merge"],
)
async def test_an_archived_project_takes_no_result(
    fields: dict[str, Any], yard_of: Any, api: AsyncClient
) -> None:
    yard = await yard_of(notices=False, **fields)
    thread = await yard.thread("Count")
    await yard.run(thread, "0a" * 20)
    url = f"{URL}/{yard.project_id}"
    assert (await api.post(f"{url}/archive")).status_code == 200
    close = f"/api/threads/{thread}/close"
    refused = await api.post(close, json={"take_result": True})
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "The project is archived. It takes no task.",
    )
    assert await yard.handed_out() == []
    assert (await yard.state(thread), await yard.result(thread)) == ("open", None)
    assert len((await api.get(f"/api/threads/{thread}/runs")).json()) == 1
    # Closing it without the result stays possible.
    closed = await api.post(close, json={"take_result": False})
    assert (closed.status_code, closed.json()["state"]) == (200, "closed")
    assert closed.json()["result"]["state"] == "not_asked"


async def _console(threads: Threads, project_id: UUID) -> UUID:
    found = await threads.of_project(project_id)
    return next(one.id for one in found if one.kind == ThreadKind.CONSOLE)


async def test_a_project_with_open_work_is_not_archived(
    api: AsyncClient, projects: Projects, threads: Threads, work: Work
) -> None:
    project = await projects.enter("parking")
    thread = await threads.open(project.id, "Count", None)
    first = await threads.enter(thread.id, "a")
    for task in "bc":
        await threads.enter(thread.id, task)
    family = await work(first)
    await family.ask(family.root)
    await family.wait("ask")
    refused = await api.post(f"{URL}/{project.id}/archive")
    assert refused.status_code == 409
    # The question of the agent began a run of the console.
    assert refused.json()["detail"] == (
        "The project has open work. Runs at work: 2. Runs waiting in a line: 2."
        " Questions and commands for a person: 1."
    )
    assert await _names(api) == ["parking"]


async def test_the_name_of_an_archived_project_is_free(
    api: AsyncClient, projects: Projects
) -> None:
    ids = []
    for _ in "ab":
        project = await projects.enter("parking")
        ids.append(project.id)
        assert (await api.post(f"{URL}/{project.id}/archive")).status_code == 200
    await projects.enter("parking")
    assert await _names(api, archived="true") == ["parking"] * 3

    first = f"{URL}/{ids[0]}"
    for body in (None, {"name": "parking"}):
        taken = await api.post(f"{first}/take-back", json=body)
        assert taken.status_code == 409
        assert taken.json()["detail"] == "Another project has this name."
    assert (await api.get(first)).json()["archived_at"] is not None
    back = await api.post(f"{first}/take-back", json={"name": "lots"})
    assert (back.json()["name"], back.json()["archived_at"]) == ("lots", None)
    # One that is not in the archive keeps its name.
    again = await api.post(f"{first}/take-back", json={"name": "other"})
    assert again.json() == back.json()
    assert await _names(api) == ["lots", "parking"]


async def test_who_may_not_archive(api: AsyncClient, projects: Projects) -> None:
    project = await projects.enter("parking")
    other = {"Origin": "https://other.example"}
    for what in ("archive", "take-back"):
        assert (await api.post(f"{URL}/{uuid4()}/{what}")).status_code == 404
        refused = await api.post(f"{URL}/{project.id}/{what}", headers=other)
        assert refused.status_code == 403
    wrong = await api.post(f"{URL}/{project.id}/take-back", json={"name": "Two words"})
    assert wrong.status_code == 422
