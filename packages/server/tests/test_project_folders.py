"""A project names folders that its agents read."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.threads import Threads

Work = Callable[[UUID], Awaitable[Any]]


async def test_a_person_names_the_folders_of_a_project(api: AsyncClient) -> None:
    new = {"name": "lots", "folders": ["plans"]}
    project = (await api.post("/api/projects", json=new)).json()
    assert project["folders"] == ["plans"]
    url = f"/api/projects/{project['id']}"
    changed = await api.patch(url, json={"folders": ["plans", "Old_papers.2026"]})
    assert changed.json()["folders"] == ["plans", "Old_papers.2026"]
    # What is left out stays.
    changed = await api.patch(url, json={"description": "All lots."})
    assert changed.json()["folders"] == ["plans", "Old_papers.2026"]


@pytest.mark.parametrize(
    "names",
    [
        ["../plans"],
        ["a/b"],
        ["two words"],
        [""],
        ["a..b"],
        # An agent could not tell it from a part of its workplace.
        ["temp"],
        ["Working-Copy"],
        ["plans", "plans"],
        [f"folder-{number}" for number in range(21)],
    ],
    ids=lambda names: names[0] or "empty",
)
async def test_a_name_that_leads_elsewhere_is_refused(
    names: list[str], api: AsyncClient
) -> None:
    new = {"name": "lots", "folders": names}
    assert (await api.post("/api/projects", json=new)).status_code == 422


async def test_the_agents_of_a_project_learn_its_folders(
    projects: Projects, threads: Threads, work: Work
) -> None:
    for folders in ((), ("plans",)):
        project = await projects.enter(f"lots-{len(folders)}", folders=folders)
        thread = await threads.open(project.id, "Count", None)
        family = await work(await threads.enter(thread.id, "a"))
        briefing = await family.begin(family.root)
        assert briefing.folders == folders
        assert briefing.lacks_repository
        # Without folders there would be nothing to read.
        assert ("read_file" in briefing.type.tools) == bool(folders)


async def test_a_coordinator_reads_no_folder(
    projects: Projects, threads: Threads, work: Work
) -> None:
    project = await projects.enter("lots", folders=("plans",))
    (console,) = [
        one for one in await threads.of_project(project.id) if one.kind == "console"
    ]
    family = await work(await threads.enter(console.id, "a"))
    briefing = await family.begin(family.root)
    assert briefing.folders == ()
    assert "read_file" not in briefing.type.tools
