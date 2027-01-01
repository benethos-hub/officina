"""The coordinator changes the attachments of its project when a person asks for it."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import RemoveAttachment, RemoveResult
from benethos_officina_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    SavePart,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.states import FilePlace
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from given_messages import given

NOBODY = "No person asked for this in this run. Suggest it in your answer."
NOT_NAMED = (
    "The person has not named this file. Ask with ask_above and name it. One question"
    " can name several files."
)
IS_A_RESULT = NotAllowed(
    reason="A result of the project has this name. Give the attachment another one."
)


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    """The same types. Every agent of a thread saves and reads files."""
    tools = ("save_text", "read_project_file")
    coordinator = console_types.type("coordinator")
    assert coordinator is not None
    others = (
        console_types.type(name) for name in ("dispatcher", "all", "parent", "own")
    )
    return Catalog(
        [coordinator, console_types.type("none")]  # type: ignore[list-item]
        + [
            one.model_copy(update={"tools": (*one.tools, *tools)})
            for one in others
            if one
        ]
    )


class Attachments:
    """The files of the project, and the coordinator that works on them."""

    def __init__(
        self, coordinator: Any, project: Any, agent_files: AgentFiles, api: AsyncClient
    ) -> None:
        self._coordinator = coordinator
        self._files = agent_files
        self._api = api
        self._url = f"/api/projects/{project.project_id}/files"

    def parts(self, name: str, content: bytes = b"a", **more: Any) -> list[SavePart]:
        """Return the parts in which the coordinator saves a file."""
        file_id = uuid4()
        return [
            given(
                SavePart,
                agent_id=self._coordinator.id,
                turn=self._coordinator.family.turn_of(self._coordinator.id),
                file_id=file_id,
                name=name,
                size=len(content),
                number=start // FILE_PART + 1,
                content=content[start : start + FILE_PART],
                **{"as_attachment": True} | more,
            )
            for start in range(0, len(content), FILE_PART)
        ]

    async def save(self, name: str = "hours.md", **more: Any) -> Any:
        """Let the coordinator save a file. Return what it is told."""
        return await self._files.save_part(self.parts(name, **more)[0])

    async def remove(self, name: str = "hours.md") -> str:
        call = self._coordinator.call(RemoveAttachment(name=name))
        return str(await self._coordinator.send(call))

    async def give(self, name: str, side: str = "attachments") -> None:
        """Save a file as a person does."""
        given = await self._api.post(
            f"{self._url}/{name}", content=b"p", params={"belongs_to": side}
        )
        assert given.status_code == 201, given.text

    async def left(self) -> dict[str, tuple[str, int, bool]]:
        """Return the side, the newest version and whether the coordinator saved it."""
        listed = (await self._api.get(self._url)).json()
        return {
            one["name"]: (one["belongs_to"], one["version"], one["by_coordinator"])
            for one in listed
        }


@pytest.fixture
def attachments(
    coordinator: Any, project: Any, agent_files: AgentFiles, api: AsyncClient
) -> Attachments:
    return Attachments(coordinator, project, agent_files, api)


async def test_a_person_asks_for_an_attachment(
    attachments: Attachments, coordinator: Any, project: Any, agent_files: AgentFiles
) -> None:
    await coordinator.begin("Note down when the car park is open.")
    assert await attachments.save() == FileSaved(version=1)
    assert await attachments.save(made_from=1) == FileSaved(version=2)
    # Without the word the side stays, since a name has one alone.
    assert await attachments.save(as_attachment=False) == FileSaved(version=3)
    assert await attachments.left() == {"hours.md": ("attachments", 3, True)}
    # Every agent is told of it as of one that a person gave.
    thread = await project.begin(await project.thread())
    turn = thread.family.turn_of(thread.root)
    listed = await agent_files.list_files(ListFiles(agent_id=thread.root, turn=turn))
    assert isinstance(listed, FilesListed)
    (told,) = listed.files
    assert (told.name, told.belongs_to, told.by_coordinator) == (
        "hours.md",
        "attachments",
        True,
    )


async def test_the_file_of_a_person_gets_a_new_version(
    attachments: Attachments, coordinator: Any
) -> None:
    await attachments.give("hours.md")
    await coordinator.begin("On Sundays it is closed. Change that.")
    # A person can be faster here too.
    assert await attachments.save(made_from=0) == Outdated()
    assert await attachments.save(made_from=1) == FileSaved(version=2)
    assert await attachments.left() == {"hours.md": ("attachments", 2, True)}


@pytest.mark.parametrize("as_attachment", [True, False])
async def test_no_attachment_changes_without_a_person(
    as_attachment: bool, attachments: Attachments, coordinator: Any, project: Any
) -> None:
    await attachments.give("hours.md")
    await project.leave(await project.thread_of_coordinator(), "Change hours.md.")
    await coordinator.begin_by_notice()
    refused = NotAllowed(reason=NOBODY)
    assert await attachments.save(as_attachment=as_attachment) == refused
    assert await attachments.save("new.md") == refused
    # A result needs no person.
    assert await attachments.save("plan.md", as_attachment=False) == FileSaved(
        version=1
    )
    await coordinator.gets("Yes, do that.")
    saved = await attachments.save(as_attachment=as_attachment)
    assert saved == FileSaved(version=2)


async def test_an_attachment_takes_the_name_of_no_result(
    attachments: Attachments, coordinator: Any
) -> None:
    await coordinator.begin("Keep the plan for all agents.")
    assert await attachments.save("plan.md", as_attachment=False) == FileSaved(
        version=1
    )
    for made_from in (None, 0, 1):
        saved = await attachments.save("plan.md", made_from=made_from)
        assert saved == IS_A_RESULT
    assert await attachments.left() == {"plan.md": ("results", 1, True)}


async def test_an_attachment_travels_in_parts(
    attachments: Attachments, coordinator: Any, agent_files: AgentFiles
) -> None:
    await coordinator.begin("Keep the rules.")
    first, last = attachments.parts("rules.md", b"a" * FILE_PART * 2)
    assert await agent_files.save_part(first) == PartKept()
    assert await attachments.left() == {}
    # The side belongs to the file, so no part can change it.
    other = last.model_copy(update={"as_attachment": False})
    refused = NotAllowed(reason="The server does not know this file.")
    assert await agent_files.save_part(other) == refused
    assert await agent_files.save_part(last) == FileSaved(version=1)
    assert await attachments.left() == {"rules.md": ("attachments", 1, True)}


async def test_a_person_asks_for_an_attachment_to_go(
    attachments: Attachments, coordinator: Any
) -> None:
    for name in ("hours.md", "hours.md", "rules.md"):
        await attachments.give(name)
    await attachments.give("old.md")
    await coordinator.begin("We need hours.md no more.")
    assert await attachments.save(made_from=2) == FileSaved(version=3)
    assert await attachments.remove("rules.md") == NOT_NAMED
    assert await attachments.remove() == (
        "The attachment hours.md is removed. It had 3 versions. A person can bring it"
        " back for 30 days."
    )
    assert await attachments.remove() == "The project has no file hours.md."
    await coordinator.asks("May `rules.md` go too?", "Yes.")
    assert await attachments.remove("rules.md") == (
        "The attachment rules.md is removed. It had one version. A person can bring it"
        " back for 30 days."
    )
    assert await attachments.left() == {"old.md": ("attachments", 1, False)}


async def test_no_attachment_goes_without_a_person(
    attachments: Attachments, coordinator: Any, project: Any
) -> None:
    await attachments.give("hours.md")
    await project.leave(await project.thread_of_coordinator(), "Remove hours.md.")
    await coordinator.begin_by_notice()
    assert await attachments.remove() == NOBODY
    await coordinator.gets("Yes, do that.")
    # Only a thread named the file so far.
    assert await attachments.remove() == NOT_NAMED
    assert await attachments.left() == {"hours.md": ("attachments", 1, False)}


async def test_each_side_has_a_tool_of_its_own(
    attachments: Attachments, coordinator: Any
) -> None:
    await coordinator.begin("Remove plan.md and hours.md.")
    await attachments.save("plan.md", as_attachment=False)
    await attachments.save("hours.md")
    said = "plan.md is a result. remove_result removes it."
    assert await attachments.remove("plan.md") == said
    call = coordinator.call(RemoveResult(name="hours.md"))
    said = "hours.md is an attachment. remove_attachment removes it."
    assert await coordinator.send(call) == said
    assert set(await attachments.left()) == {"plan.md", "hours.md"}


async def test_on_a_disk_a_person_does_it_by_hand(
    attachments: Attachments, coordinator: Any, project: Any
) -> None:
    await attachments.give("hours.md")
    async with project.database.transaction() as data:
        await data.projects.change(project.project_id, {"files_at": FilePlace.DISK})
    await coordinator.begin("Remove hours.md and write rules.md.")
    assert await attachments.remove() == (
        "The files of this project lie on a disk. Only a person removes one there, by"
        " hand. Suggest it in your answer."
    )
    assert isinstance(await attachments.save("rules.md"), NotAllowed)
    assert set(await attachments.left()) == {"hours.md"}


async def test_a_file_of_an_agent_is_no_attachment_of_the_project(
    attachments: Attachments, coordinator: Any, project: Any, agent_files: AgentFiles
) -> None:
    await coordinator.begin("Write rules.md.")
    thread = await project.begin(await project.thread())
    turn = thread.family.turn_of(thread.root)
    (part,) = attachments.parts("rules.md")
    by_agent: dict[str, UUID | int] = {"agent_id": thread.root, "turn": turn}
    refused = await agent_files.save_part(part.model_copy(update=by_agent))
    assert isinstance(refused, NotAllowed)
    assert "Only the coordinator changes one" in refused.reason
    assert await agent_files.save_part(part) == FileSaved(version=1)
