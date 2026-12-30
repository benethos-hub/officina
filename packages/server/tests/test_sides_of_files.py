"""A file is an attachment of a person or a result of an agent."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import AsyncClient, Response

from agent_xt_common.messaging.files import (
    FILE_PART,
    FileSaved,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    ReportFile,
    SavePart,
)
from agent_xt_common.messaging.tree import NotAllowed
from agent_xt_common.states import FilePlace
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.projects.files import Files
from agent_xt_server.domain.projects.projects import Project, Projects
from agent_xt_server.domain.projects.threads import Threads

Work = Callable[[UUID], Awaitable[Any]]
OF_A_PERSON = NotAllowed(
    reason="A person gave the project this file, and no agent changes it. Save yours"
    " under another name."
)


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """The same types. The first agent of a run saves and reads files."""
    helper = catalog.type("helper")
    assert helper is not None
    tools = ("save_text", "read_project_file")
    return Catalog([catalog.root.model_copy(update={"tools": tools}), helper])


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking")


class Agent:
    """An agent of the project that saves files, moved by hand."""

    def __init__(self, files: Files, id: UUID) -> None:
        self.files = files
        self.id = id

    def parts(self, name: str, content: bytes, made_from: int | None) -> list[SavePart]:
        file_id = uuid4()
        return [
            SavePart(
                agent_id=self.id,
                turn=1,
                file_id=file_id,
                name=name,
                size=len(content),
                number=start // FILE_PART + 1,
                content=content[start : start + FILE_PART],
                made_from=made_from,
            )
            for start in range(0, len(content), FILE_PART)
        ]

    async def save(self, name: str, made_from: int | None = None) -> Any:
        return await self.files.save_part(self.parts(name, b"a", made_from)[0])

    async def report(self, name: str, version: int) -> Any:
        report = ReportFile(
            agent_id=self.id, turn=1, name=name, version=version, size=5
        )
        return await self.files.report_file(report)

    async def sees(self) -> dict[str, str]:
        """Return the files that a worker is told of, each with its side."""
        told = await self.files.list_files(ListFiles(agent_id=self.id, turn=1))
        assert isinstance(told, FilesListed)
        return {one.name: one.belongs_to for one in told.files}


@pytest.fixture
async def agent(files: Files, project: Project, threads: Threads, work: Work) -> Agent:
    thread = await threads.open(project.id, "Count", None)
    return Agent(files, (await work(await threads.enter(thread.id, "a"))).root)


class Person:
    """Saves files over the API and looks at them."""

    def __init__(self, api: AsyncClient, project: Project) -> None:
        self._api = api
        self.url = f"/api/projects/{project.id}/files"

    async def save(self, name: str, side: str | None = None) -> Response:
        query = {} if side is None else {"belongs_to": side}
        return await self._api.post(f"{self.url}/{name}", content=b"p", params=query)

    async def remove(self, name: str) -> None:
        assert (await self._api.delete(f"{self.url}/{name}")).status_code == 204

    async def sees(self) -> dict[str, tuple[str, int]]:
        """Return the side and the newest version of each file."""
        listed = (await self._api.get(self.url)).json()
        return {one["name"]: (one["belongs_to"], one["version"]) for one in listed}

    async def sides(self, name: str) -> list[str]:
        """Return the side of each version of a file."""
        versions = (await self._api.get(f"{self.url}/{name}")).json()
        return [one["belongs_to"] for one in versions]


@pytest.fixture
def person(api: AsyncClient, project: Project) -> Person:
    return Person(api, project)


async def test_the_first_save_of_a_name_decides(person: Person, agent: Agent) -> None:
    given = await person.save("fees.csv")
    assert given.json()["belongs_to"] == "attachments"
    assert (await person.save("fees.csv", "attachments")).json()["version"] == 2
    assert await agent.save("report.md") == FileSaved(version=1)
    # A person gives a result a new version, and it stays a result.
    given = await person.save("report.md", "results")
    assert (given.status_code, given.json()["belongs_to"]) == (201, "results")
    assert given.json()["run_id"] is None
    assert await agent.save("report.md", made_from=2) == FileSaved(version=3)
    assert await person.sees() == {
        "fees.csv": ("attachments", 2),
        "report.md": ("results", 3),
    }
    assert await person.sides("report.md") == ["results"] * 3
    assert await agent.sees() == {"fees.csv": "attachments", "report.md": "results"}


async def test_a_person_saves_nothing_on_the_wrong_side(
    person: Person, agent: Agent
) -> None:
    await person.save("fees.csv")
    await agent.save("report.md")
    before = await person.sees()
    for name, side, status, said in (
        (
            "report.md",
            None,
            409,
            "A result has this name. Give the attachment another name, or give the"
            " result a new version on the page Results.",
        ),
        (
            "fees.csv",
            "results",
            409,
            "An attachment has this name. Give it a new version on the page"
            " Attachments.",
        ),
        ("new.md", "results", 404, "The project has no such file."),
    ):
        refused = await person.save(name, side)
        assert (refused.status_code, refused.json()["detail"]) == (status, said)
    assert (await person.save("new.md", "both")).status_code == 422
    assert await person.sees() == before


async def test_no_agent_saves_under_the_name_of_an_attachment(
    person: Person, agent: Agent
) -> None:
    await person.save("fees.csv")
    assert await agent.save("fees.csv") == OF_A_PERSON
    # The same holds when it changes one that it read, whatever version that was.
    for version in (1, 2):
        assert await agent.save("fees.csv", made_from=version) == OF_A_PERSON
    assert await agent.save("gone.csv", made_from=1) == Outdated()
    assert await person.sees() == {"fees.csv": ("attachments", 1)}


async def test_a_person_can_be_faster_than_a_file_in_parts(
    person: Person, agent: Agent
) -> None:
    first, second, last = agent.parts("report.pdf", b"a" * FILE_PART * 3, None)
    assert await agent.files.save_part(first) == PartKept()
    # Nobody has the name yet.
    assert (await person.save("report.pdf")).status_code == 201
    for part in (second, last, first):
        assert await agent.files.save_part(part) == OF_A_PERSON
    assert await person.sees() == {"report.pdf": ("attachments", 1)}


async def test_a_name_that_was_removed_is_free_for_the_other_side(
    person: Person, agent: Agent
) -> None:
    await person.save("fees.csv")
    await person.remove("fees.csv")
    assert await agent.save("fees.csv") == FileSaved(version=1)
    assert await person.sees() == {"fees.csv": ("results", 1)}
    await person.remove("fees.csv")
    assert (await person.save("fees.csv")).status_code == 201
    assert await person.sees() == {"fees.csv": ("attachments", 1)}


async def test_what_was_saved_before_there_were_sides_has_one(
    person: Person, agent: Agent, tables: str
) -> None:
    await agent.save("report.md")
    for _ in range(2):
        await person.save("fees.csv")
    # An agent could change the file of a person then.
    with psycopg.connect(tables) as connection:
        connection.execute(
            "UPDATE files SET run_id = (SELECT run_id FROM files WHERE name ="
            " 'report.md') WHERE name = 'fees.csv' AND version = 2"
        )
    assert await person.sees() == {
        "fees.csv": ("attachments", 2),
        "report.md": ("results", 1),
    }
    assert await person.sides("fees.csv") == ["attachments"] * 2
    assert await agent.save("fees.csv") == OF_A_PERSON


async def test_the_server_knows_an_attachment_on_a_disk_by_its_number(
    person: Person, agent: Agent, project: Project, projects: Projects
) -> None:
    await projects.change(project.id, files_at=FilePlace.DISK)
    # Two versions of this name lie there, and no agent reported one.
    assert await agent.report("fees.csv", 3) == OF_A_PERSON
    assert await agent.report("report.md", 1) == FileSaved(version=1)
    # A person can lay a version of a result beside it by hand.
    assert await agent.report("report.md", 3) == FileSaved(version=3)
    # A report that comes again changes nothing.
    assert await agent.report("report.md", 1) == FileSaved(version=1)
    assert await person.sees() == {"report.md": ("results", 3)}
    # The server takes no file for a disk, on no side.
    for name, side in (("new.csv", "attachments"), ("report.md", "results")):
        refused = await person.save(name, side)
        assert refused.status_code == 409
        assert "lie on a disk of the workers" in refused.json()["detail"]
