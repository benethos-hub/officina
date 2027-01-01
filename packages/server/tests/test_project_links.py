"""A project names pages that its agents read."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import RemoveLink
from benethos_officina_common.messaging.files import ListFiles
from benethos_officina_common.messaging.links import MAX_LINKS, ProjectLink
from benethos_officina_server.domain.copies import fitted
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.links import Links
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.shared.projects import LinkFields

Work = Callable[[UUID], Awaitable[Any]]
RULES = {
    "name": "rules",
    "address": "https://rules.example/parking?page=2",
    "inside": False,
}
WIKI = {"name": "wiki", "address": "http://10.0.0.7:8080/fees", "inside": True}


async def _enter(api: AsyncClient, *links: dict[str, Any]) -> str:
    """Enter a project with links and return its address."""
    new = {"name": "lots", "links": links}
    return f"/api/projects/{(await api.post('/api/projects', json=new)).json()['id']}"


async def _links(api: AsyncClient, url: str) -> Any:
    return (await api.get(url)).json()["links"]


async def test_a_person_adds_changes_and_removes_a_link(api: AsyncClient) -> None:
    url = await _enter(api, RULES)
    # The mark for a page inside is off unless a person sets it.
    plain = {"name": "docs", "address": "https://docs.example/"}
    added = await api.post(f"{url}/links", json=plain)
    assert (added.status_code, added.json()) == (201, plain | {"inside": False})
    assert (await api.post(f"{url}/links", json=WIKI)).json() == WIKI

    # A link keeps its place in the list, also under a new name.
    docs = plain | {"name": "papers", "inside": True}
    changed = await api.put(f"{url}/links/docs", json=docs)
    assert (changed.status_code, changed.json()) == (200, docs)
    assert await _links(api, url) == [RULES, docs, WIKI]
    moved = RULES | {"address": "https://rules.example/new"}
    await api.put(f"{url}/links/rules", json=moved)
    assert (await api.delete(f"{url}/links/papers")).status_code == 204
    assert await _links(api, url) == [moved, WIKI]


async def test_two_persons_do_not_undo_each_other(api: AsyncClient) -> None:
    url = await _enter(api, RULES, WIKI)
    docs = {"name": "docs", "address": "https://docs.example/"}
    answers = await asyncio.gather(
        api.post(f"{url}/links", json=docs),
        api.delete(f"{url}/links/rules"),
        api.patch(url, json={"description": "All lots."}),
    )
    assert [one.status_code for one in answers] == [201, 204, 200]
    project = (await api.get(url)).json()
    assert [one["name"] for one in project["links"]] == ["wiki", "docs"]
    assert project["description"] == "All lots."
    # So nobody sends the whole list any more.
    assert (await api.patch(url, json={"links": []})).status_code == 422


async def test_what_does_not_fit_changes_no_link(api: AsyncClient) -> None:
    many = [RULES | {"name": f"rules-{number}"} for number in range(MAX_LINKS)]
    url = await _enter(api, *many)
    taken = {"name": "rules-1", "address": "https://docs.example/"}
    has_it = "The project has a link rules-1 already."
    full = "The project has 20 links, which is the limit."
    unknown = "The project has no link docs."
    for method, path, body, status, said in (
        ("POST", "links", taken, 409, has_it),
        ("POST", "links", taken | {"name": "docs"}, 409, full),
        ("PUT", "links/rules-0", taken, 409, has_it),
        ("PUT", "links/docs", taken | {"name": "docs"}, 404, unknown),
        ("DELETE", "links/docs", None, 404, unknown),
    ):
        answer = await api.request(method, f"{url}/{path}", json=body)
        assert (answer.status_code, answer.json()["detail"]) == (status, said)
    # A wrong address is refused as when a project is entered.
    wrong = {"name": "rules-0", "address": "https://name:word@rules.example/"}
    for method, path in (("POST", "links"), ("PUT", "links/rules-0")):
        assert (await api.request(method, f"{url}/{path}", json=wrong)).is_client_error
    assert await _links(api, url) == many
    part = RULES | {"name": "skills"}
    for method, path in (("POST", "links"), ("PUT", "links/rules-0")):
        assert (
            await api.request(method, f"{url}/{path}", json=part)
        ).status_code == 422
    assert await _links(api, url) == many
    # A link that changes needs no more room, and one that goes leaves some.
    assert (await api.put(f"{url}/links/rules-1", json=taken)).status_code == 200
    await api.delete(f"{url}/links/rules-0")
    docs = taken | {"name": "docs"}
    assert (await api.post(f"{url}/links", json=docs)).status_code == 201


async def test_who_may_change_a_link_and_who_hears_of_it(
    api: AsyncClient, live: Live
) -> None:
    url = await _enter(api, RULES)
    unknown = f"/api/projects/{uuid4()}"
    other = {"Origin": "https://other.example"}
    changes: list[tuple[str, str, Any]] = [
        ("POST", "links", WIKI),
        ("PUT", "links/wiki", WIKI),
        ("DELETE", "links/wiki", None),
    ]
    for method, path, body in changes:
        answer = await api.request(method, f"{unknown}/{path}", json=body)
        assert answer.status_code == 404
        assert answer.json()["detail"] == "There is no project with this id."
        answer = await api.request(method, f"{url}/{path}", json=body, headers=other)
        assert answer.status_code == 403
    with live.changes() as told:
        for method, path, body in changes:
            answer = await api.request(method, f"{url}/{path}", json=body)
            assert answer.is_success, path
            project_id = UUID(url.rpartition("/")[2])
            assert await told.next() == Change("project", project_id=project_id)


@pytest.mark.parametrize(
    "links",
    [
        [{"name": "two words", "address": "https://rules.example/"}],
        [{"name": "", "address": "https://rules.example/"}],
        # An agent could not tell these from a part of its workplace.
        [{"name": "temp", "address": "https://temp.example/"}],
        [{"name": "Working-Copy", "address": "https://copy.example/"}],
        [{"name": "rules", "address": "ftp://rules.example/"}],
        [{"name": "rules", "address": "file:///etc/hosts"}],
        [{"name": "rules", "address": "https://"}],
        [{"name": "rules", "address": "https:///parking"}],
        [{"name": "rules", "address": "https://rules.example:99999/"}],
        [{"name": "rules", "address": "https://name:word@rules.example/"}],
        [{"name": "rules", "address": "https://rules.example/a b"}],
        [{"name": "rules"}],
        [RULES, WIKI | {"name": "rules"}],
        [RULES | {"name": f"rules-{number}"} for number in range(21)],
    ],
    ids=lambda links: str(links[0].get("address")) + str(len(links)),
)
async def test_what_is_no_link_is_refused(
    links: list[dict[str, Any]], api: AsyncClient
) -> None:
    new = {"name": "lots", "links": links}
    assert (await api.post("/api/projects", json=new)).status_code == 422


def test_a_stored_link_with_the_name_of_a_part_is_read_and_can_be_removed() -> None:
    assert ProjectLink(name="temp", address="https://temp.example/").name == "temp"
    assert RemoveLink(name="temp").name == "temp"


async def test_the_agents_of_a_project_learn_its_links(
    projects: Projects,
    threads: Threads,
    work: Work,
    agent_files: AgentFiles,
    links: Links,
) -> None:
    link = LinkFields(name="wiki", address="http://10.0.0.7:8080/fees", inside=True)
    project = await projects.enter("lots", links=(link,))
    thread = await threads.open(project.id, "Count", None)
    family = await work(await threads.enter(thread.id, "a"))
    turn = (await family.begin(family.root)).turn
    asks = ListFiles(agent_id=family.root, turn=turn, with_files=False)
    assert (await agent_files.list_files(asks)).links == (ProjectLink(**link),)
    # One that a person removes is gone at once.
    await links.remove_link(project.id, "wiki")
    assert (await agent_files.list_files(asks)).links == ()
    # A coordinator reads the papers alone.
    (console,) = [
        one for one in await threads.of_project(project.id) if one.kind == "console"
    ]
    family = await work(await threads.enter(console.id, "a"))
    turn = (await family.begin(family.root)).turn
    asks = ListFiles(agent_id=family.root, turn=turn)
    assert (await agent_files.list_files(asks)).links == ()


async def test_an_agent_that_reads_links_keeps_the_tools_for_source_code(
    projects: Projects, threads: Threads, work: Work
) -> None:
    link = LinkFields(name="parking", address="https://git.example/parking")
    project = await projects.enter("lots", links=(link,))
    thread = await threads.open(project.id, "Count", None)
    family = await work(await threads.enter(thread.id, "a"))
    kind = (await family.begin(family.root)).type
    for tools in (("read_file", "list_folder"), ("read_file", "read_page")):
        given = kind.model_copy(update={"tools": tools, "workplace": "none"})
        kept = set(fitted(given, project).tools)
        assert kept == (set(tools) if "read_page" in tools else set())
