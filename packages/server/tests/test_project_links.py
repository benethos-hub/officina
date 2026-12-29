"""A project names pages that its agents read."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from agent_xt_common.messaging.links import ProjectLink
from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.shared.records import LinkFields

Work = Callable[[UUID], Awaitable[Any]]
RULES = {"name": "rules", "address": "https://rules.example/parking?page=2"}
WIKI = {"name": "wiki", "address": "http://10.0.0.7:8080/fees", "inside": True}


async def test_a_person_names_the_links_of_a_project(api: AsyncClient) -> None:
    new = {"name": "lots", "links": [RULES]}
    project = (await api.post("/api/projects", json=new)).json()
    # The mark for a page inside is off unless a person sets it.
    assert project["links"] == [RULES | {"inside": False}]
    url = f"/api/projects/{project['id']}"
    changed = await api.patch(url, json={"links": [WIKI, RULES]})
    assert changed.json()["links"] == [WIKI, RULES | {"inside": False}]
    changed = await api.patch(url, json={"description": "All lots."})
    assert len(changed.json()["links"]) == 2


@pytest.mark.parametrize(
    "links",
    [
        [{"name": "two words", "address": "https://rules.example/"}],
        [{"name": "", "address": "https://rules.example/"}],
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


async def test_the_agents_of_a_project_learn_its_links(
    projects: Projects, threads: Threads, work: Work
) -> None:
    link = LinkFields(name="wiki", address="http://10.0.0.7:8080/fees", inside=True)
    project = await projects.enter("lots", links=(link,))
    thread = await threads.open(project.id, "Count", None)
    family = await work(await threads.enter(thread.id, "a"))
    assert (await family.begin(family.root)).links == (ProjectLink(**link),)
    # A coordinator reads the papers alone.
    (console,) = [
        one for one in await threads.of_project(project.id) if one.kind == "console"
    ]
    family = await work(await threads.enter(console.id, "a"))
    assert (await family.begin(family.root)).links == ()
