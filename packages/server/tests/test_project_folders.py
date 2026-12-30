"""A project names folders that its agents read."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.files import ListFiles
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads

Work = Callable[[UUID], Awaitable[Any]]


async def test_a_person_adds_and_removes_a_folder(api: AsyncClient) -> None:
    new = {"name": "lots", "folders": ["plans"]}
    project = (await api.post("/api/projects", json=new)).json()
    assert project["folders"] == ["plans"]
    url = f"/api/projects/{project['id']}"
    old = {"name": "Old_papers.2026"}
    added = await api.post(f"{url}/folders", json=old)
    assert (added.status_code, added.json()) == (201, old)
    changed = await api.patch(url, json={"description": "All lots."})
    assert changed.json()["folders"] == ["plans", "Old_papers.2026"]
    # A whole list would undo what somebody else did meanwhile, so none is taken.
    assert (await api.patch(url, json={"folders": []})).status_code == 422
    assert (await api.delete(f"{url}/folders/plans")).status_code == 204
    assert (await api.get(url)).json()["folders"] == ["Old_papers.2026"]


async def test_what_does_not_fit_changes_no_folder(api: AsyncClient) -> None:
    many = [f"folder-{number}" for number in range(20)]
    new = {"name": "lots", "folders": many}
    url = f"/api/projects/{(await api.post('/api/projects', json=new)).json()['id']}"
    for name, said in (
        ("folder-3", "The project has a folder folder-3 already."),
        ("plans", "The project has 20 folders, which is the limit."),
    ):
        refused = await api.post(f"{url}/folders", json={"name": name})
        assert (refused.status_code, refused.json()["detail"]) == (409, said)
    # An agent could not tell this one from a part of its workplace.
    for name in ("temp", "../plans", ""):
        refused = await api.post(f"{url}/folders", json={"name": name})
        assert refused.status_code == 422
    gone = await api.delete(f"{url}/folders/plans")
    assert gone.status_code == 404
    assert gone.json()["detail"] == "The project has no folder plans."
    assert (await api.get(url)).json()["folders"] == many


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
    projects: Projects, threads: Threads, work: Work, files: Files
) -> None:
    for folders in ((), ("plans",)):
        project = await projects.enter(f"lots-{len(folders)}", folders=folders)
        thread = await threads.open(project.id, "Count", None)
        family = await work(await threads.enter(thread.id, "a"))
        briefing = await family.begin(family.root)
        listed = await files.list_files(
            ListFiles(agent_id=family.root, turn=briefing.turn)
        )
        assert listed.folders == folders
        assert briefing.lacks_repository
        # Without folders there would be nothing to read.
        assert ("read_file" in briefing.type.tools) == bool(folders)


async def test_a_coordinator_reads_no_folder(
    projects: Projects, threads: Threads, work: Work, files: Files
) -> None:
    project = await projects.enter("lots", folders=("plans",))
    (console,) = [
        one for one in await threads.of_project(project.id) if one.kind == "console"
    ]
    family = await work(await threads.enter(console.id, "a"))
    briefing = await family.begin(family.root)
    listed = await files.list_files(ListFiles(agent_id=family.root, turn=briefing.turn))
    assert listed.folders == ()
    assert "read_file" not in briefing.type.tools
