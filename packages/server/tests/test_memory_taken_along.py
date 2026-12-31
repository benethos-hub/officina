"""A person takes the memory of a project along, with the whole project."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from uuid import UUID
from zipfile import ZipFile

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.memory import (
    Evidence,
    PointKind,
    TakeBackPoint,
)
from benethos_officina_common.states import PointLevel, RunState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.memory import written_out
from benethos_officina_server.domain.memory.by_person import MemoryByPerson, NewEntry
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.shared import times
from benethos_officina_server.shared.memory import NewPoint, SubjectOfMemory


@pytest.fixture
def catalog(memory_types: list[AgentType]) -> Catalog:
    partner = memory_types[0].model_copy(update={"name": "chat-partner"})
    return Catalog([*memory_types, partner])


@pytest.fixture
def memory_files(database: Database) -> MemoryWrittenOut:
    return MemoryWrittenOut(database)


@pytest.fixture
async def project_id(threads: Threads, console: UUID) -> UUID:
    found = (await threads.one(console)).project_id
    assert found is not None
    return found


async def _written(memory_files: MemoryWrittenOut, project_id: UUID) -> dict[str, str]:
    part = await memory_files.of_project(project_id)
    return {file.path: str(file.text) async for file in part.files}


async def test_the_whole_archive_holds_the_memory(
    api: AsyncClient, project_id: UUID, by_person: MemoryByPerson
) -> None:
    async def download() -> dict[str, str]:
        answer = await api.get(f"/api/projects/{project_id}/download")
        assert answer.status_code == 200, answer.text
        with ZipFile(BytesIO(answer.content)) as archive:
            assert archive.testzip() is None
            return {one: archive.read(one).decode() for one in archive.namelist()}

    empty = await download()
    assert [one for one in empty if one.startswith("memory/")] == []
    assert "## Memory\n\nIts memory is empty." in empty["project.md"]
    number = await by_person.write(
        project_id, NewEntry(kind=PointKind.FACT, text="Two gates.")
    )
    found = await download()
    path = f"memory/project/{number}-two-gates.md"
    assert [one for one in found if one.startswith("memory/")] == [path]
    assert "holds the one point of its memory" in found["project.md"]
    results = await api.get(f"/api/projects/{project_id}/results/download")
    with ZipFile(BytesIO(results.content)) as archive:
        assert archive.namelist() == []


async def test_an_entry_has_everything_that_is_stored_of_it(
    project_id: UUID,
    by_person: MemoryByPerson,
    memory_files: MemoryWrittenOut,
    signed_in: Any,
) -> None:
    by = UUID(signed_in.user["id"])
    entry = NewEntry(
        kind=PointKind.FACT,
        text="Two gates.\n\nBoth are open.",
        line="How many gates \u00c4RA has: 2!",
        reason="The plan needs it.",
        evidence=(Evidence(sort="file", text="plan.md:3"),),
        pinned=True,
    )
    number = await by_person.write(project_id, entry, by=by)
    await by_person.change(
        number, why="One was built.", by=by, text="Three gates.", evidence=()
    )
    [(path, text)] = (await _written(memory_files, project_id)).items()
    assert path == f"memory/project/{number}-how-many-gates-ara-has-2.md"
    head, steps = text.split("\n\n## Steps\n\n")
    lines = head.splitlines()
    assert lines[0] == "# How many gates \u00c4RA has: 2!"
    assert lines[2] == f"- Point {number}, fact, in use, pinned"
    assert lines[3] == "- Belongs to: the project"
    assert lines[4].startswith("- A person wrote it on ")
    assert head.endswith("Three gates.\n\n## Why it matters\n\nThe plan needs it.")
    wrote, changed = steps.split("\n- ")
    assert wrote.endswith(f" UTC, {signed_in.user['name']}: written")
    assert changed.split("reworded")[1] == (
        "\n\n  Reason:\n\n  > One was built."
        "\n\n  Before that, text:\n\n  > Two gates.\n  >\n  > Both are open."
        "\n\n  Before that, evidence:\n\n  > file plan.md:3\n"
    )


async def test_every_level_and_every_state_goes_along(
    project_id: UUID,
    marking: Any,
    threads: Threads,
    by_person: MemoryByPerson,
    memory_files: MemoryWrittenOut,
) -> None:
    kept = await marking.mark(text="The fee is 2 euros.")
    gone = await marking.mark(text="\u4e8c")
    await marking.told(TakeBackPoint(point=gone, reason="Wrong."))
    await marking.family.finish(marking.root)
    blocked = await by_person.write(
        project_id, NewEntry(kind=PointKind.WARNING, text="A dog.")
    )
    await by_person.block(blocked, "It moved.")
    note = await by_person.write_note(project_id, "Ask for the plan.")
    found = await _written(memory_files, project_id)

    agent = 'an agent of the type dispatcher in run 1 of the thread "Fees"'
    mine = found[f"memory/agents/{kept}-the-fee-is-2-euros.md"]
    assert f"- Belongs to: {agent}\n" in mine
    assert f"- Point {kept}, fact, in use\n" in mine
    # A text without a letter of the alphabet leaves the kind for the name.
    back = found[f"memory/agents/{gone}-fact.md"]
    assert f"- Point {gone}, fact, taken back\n" in back
    assert "  > Wrong." in back
    dog = found[f"memory/project/{blocked}-a-dog.md"]
    assert f"- Point {blocked}, warning, blocked\n" in dog
    noted = found[f"memory/notes/{note}-ask-for-the-plan.md"]
    assert "- Belongs to: the coordinator, who keeps it as a note\n" in noted
    # The run handed its point on to the thread when it ended.
    [handed_on] = [one for path, one in found.items() if "/threads/" in path]
    assert '- Belongs to: the thread "Fees"\n' in handed_on
    assert f"- Made from point {kept}\n" in handed_on
    assert "the server: handed on" in handed_on


@pytest.fixture
def on_another_day(monkeypatch: pytest.MonkeyPatch) -> str:
    """Let every time of this machine be of one day, and return that day."""
    monkeypatch.setattr(
        times, "of_this_machine", lambda _: datetime(2001, 2, 3, tzinfo=UTC)
    )
    return "2001-02-03"


async def test_the_days_are_those_of_the_machine(
    project_id: UUID,
    by_person: MemoryByPerson,
    memory_files: MemoryWrittenOut,
    on_another_day: str,
) -> None:
    await by_person.write(project_id, NewEntry(kind=PointKind.FACT, text="Two gates."))
    [(_, text)] = (await _written(memory_files, project_id)).items()
    assert f"\n- Last change: {on_another_day}\n" in text


async def test_the_directory_by_subject_goes_along(
    project_id: UUID,
    marking: Any,
    by_person: MemoryByPerson,
    memory_files: MemoryWrittenOut,
    database: Database,
) -> None:
    number = await by_person.write(
        project_id, NewEntry(kind=PointKind.FACT, text="Two gates.")
    )
    gates = SubjectOfMemory(
        name="Gates", says="How many.", entries=(number,), words=None, found=None
    )
    async with database.transaction() as data:
        await data.directories.ask(project_id, 1)
        await data.directories.write(
            project_id, marking.family.run_id, gates.written, [gates]
        )
    part = await memory_files.of_project(project_id)
    assert "`memory/directory.md`" in part.about
    first = await anext(part.files)
    assert first.path == "memory/directory.md"
    assert str(first.text).endswith(f"- Gates: How many. Entry {number}.\n")


async def test_the_memory_is_read_in_parts(
    project_id: UUID,
    by_person: MemoryByPerson,
    memory_files: MemoryWrittenOut,
    projects: Projects,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(written_out, "_AT_ONCE", 2)
    numbers = [
        await by_person.write(project_id, NewEntry(kind=PointKind.FACT, text="a" * 90))
        for _ in range(5)
    ]
    other = await projects.enter("other")
    await by_person.write(
        other.id, NewEntry(kind=PointKind.FACT, text="Not of this project.")
    )
    found = await _written(memory_files, project_id)
    assert list(found) == [f"memory/project/{n}-{'a' * 50}.md" for n in numbers]


async def test_what_an_agent_marked_in_a_chat_moves_along(
    project_id: UUID,
    chats: Chats,
    work: Any,
    database: Database,
    memory_files: MemoryWrittenOut,
) -> None:
    chat = await chats.begin("How many cars?")
    family = await work((await chats.runs(chat.id))[-1].id)
    async with database.transaction() as data:
        await data.points.add(
            NewPoint(
                level=PointLevel.AGENT,
                project_id=None,
                agent_id=family.root,
                turn=1,
                kind=PointKind.FACT,
                text="Nine cars.",
                found_by=family.root,
            )
        )
    await family.finish(family.root, "Nine.")
    assert (await chats.runs(chat.id))[-1].state == RunState.FINISHED
    assert await _written(memory_files, project_id) == {}
    await chats.move(chat.id, project_id)
    [text] = (await _written(memory_files, project_id)).values()
    assert "Nine cars." in text
