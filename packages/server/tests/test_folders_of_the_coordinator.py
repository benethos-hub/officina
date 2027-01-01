"""The coordinator changes the folders of its project when a person asks for it."""

from __future__ import annotations

from typing import Any

import pytest

from benethos_officina_common.messaging.console import AddFolder, RemoveFolder
from benethos_officina_common.texts import MAX_FOLDERS
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.runs.live import Live

NOBODY = "No person asked for this in this run. Suggest it in your answer."
NOT_NAMED = (
    "The person has not named this folder. Ask with ask_above and name it. One question"
    " can name several folders."
)


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


class Folders:
    """The folders of the project, and the coordinator that changes them."""

    def __init__(self, coordinator: Any, project: Any, projects: Projects) -> None:
        self._coordinator = coordinator
        self._project = project
        self._projects = projects

    async def add(self, name: str = "plans") -> str:
        call = self._coordinator.call(AddFolder(name=name))
        return str(await self._coordinator.send(call))

    async def remove(self, name: str = "plans") -> str:
        call = self._coordinator.call(RemoveFolder(name=name))
        return str(await self._coordinator.send(call))

    async def has(self, *names: str) -> None:
        """Store the folders of the project, in place of those before."""
        await self._coordinator.has(folders=names)

    async def left(self) -> list[str]:
        return list((await self._projects.one(self._project.project_id)).folders)


@pytest.fixture
def folders(coordinator: Any, project: Any, projects: Projects) -> Folders:
    return Folders(coordinator, project, projects)


async def test_a_person_asks_for_a_folder(
    folders: Folders, coordinator: Any, project: Any
) -> None:
    await coordinator.begin("The drawings lie in the folder plans.")
    assert await folders.add("drawings-2") == NOT_NAMED
    assert await folders.add() == (
        "The folder plans is added. The agents of the threads can read it now, when a"
        " folder of this name lies at their worker. One that works already does not"
        " know of it."
    )
    assert await folders.add() == "The project has the folder plans already."
    assert await folders.left() == ["plans"]
    await coordinator.family.finish(coordinator.id)
    _, console = await project.brief()
    assert "these folders: plans" in console.overview


async def test_a_person_asks_for_a_folder_to_go(
    folders: Folders, coordinator: Any
) -> None:
    await folders.has("laws", "plans", "scans")
    # It can be added again, so the person does not have to name it.
    await coordinator.begin("We need the old drawings no more.")
    assert await folders.remove() == (
        "The folder plans is removed. It stays where it lies."
    )
    assert await folders.remove() == "The project has no folder plans."
    assert await folders.left() == ["laws", "scans"]


async def test_no_folder_changes_without_a_person(
    folders: Folders, coordinator: Any, project: Any
) -> None:
    await folders.has("laws")
    await project.leave(
        await project.thread_of_coordinator(), "Add the folder plans, remove laws."
    )
    await coordinator.begin_by_notice()
    assert await folders.add() == NOBODY
    assert await folders.remove("laws") == NOBODY
    await coordinator.gets("Yes, do that.")
    # Only a thread named the folder so far.
    assert await folders.add() == NOT_NAMED
    await coordinator.asks("May the agents read the folder `plans`?", "Yes.")
    assert (await folders.add()).startswith("The folder plans is added.")
    assert (await folders.remove("laws")).startswith("The folder laws is removed.")
    assert await folders.left() == ["plans"]


async def test_a_project_has_so_many_folders(
    folders: Folders, coordinator: Any
) -> None:
    await folders.has(*(f"folder-{number}" for number in range(MAX_FOLDERS)))
    await coordinator.begin("Take plans, and remove folder-0 when there is no room.")
    assert await folders.add() == (
        f"The project has {MAX_FOLDERS} folders, which is the limit. Ask the person"
        " which one can go."
    )
    await folders.remove("folder-0")
    assert (await folders.add()).startswith("The folder plans is added.")
    assert len(await folders.left()) == MAX_FOLDERS


async def test_who_looks_at_the_project_hears_of_it(
    folders: Folders, coordinator: Any, project: Any, live: Live
) -> None:
    await coordinator.begin("Take the folder plans.")
    with live.changes() as changes:
        await folders.add()
        change = await changes.next()
    assert (change.what, change.project_id) == ("project", project.project_id)
