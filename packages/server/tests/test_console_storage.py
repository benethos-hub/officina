"""What the console of a project needs is stored and read back."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError

from agent_xt_common.messaging.console import ConsoleAnswer, Done
from agent_xt_common.messaging.tree import NotAllowed
from agent_xt_common.states import (
    Author,
    HeldFor,
    NoticeReason,
    ThreadKind,
)
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.shared.records import NewNotice, NewThread


@pytest.fixture
async def console(database: Database, projects: Projects) -> UUID:
    return await _console(database, (await projects.enter("parking")).id)


async def _console(database: Database, project_id: UUID) -> UUID:
    thread = NewThread(
        id=uuid4(),
        project_id=project_id,
        title="Console",
        short="console",
        kind=ThreadKind.CONSOLE,
        opened_by=Author.SERVER,
    )
    async with database.transaction() as data:
        await data.threads.add(thread)
    return thread.id


async def test_a_project_has_one_console(
    database: Database, projects: Projects, console: UUID
) -> None:
    async with database.transaction() as data:
        thread = await data.threads.one(console)
    assert thread is not None
    assert (thread.kind, thread.opened_by) == (ThreadKind.CONSOLE, Author.SERVER)
    with pytest.raises(IntegrityError):
        await _console(database, thread.project_id)
    await _console(database, (await projects.enter("reading")).id)


async def test_a_line_says_why_it_is_held(
    database: Database, threads: Threads, console: UUID
) -> None:
    run_id = await threads.enter(console, "a task")
    async with database.transaction() as data:
        await data.threads.hold(console, run_id, HeldFor.NOTICES)
        held = await data.threads.one(console)
        await data.threads.release(console)
        free = await data.threads.one(console)
    assert held is not None
    assert free is not None
    assert (held.held_by, held.held_for) == (run_id, HeldFor.NOTICES)
    assert (free.held_by, free.held_for) == (None, None)


async def test_the_notices_of_a_run_keep_their_order(
    database: Database, threads: Threads, console: UUID, api: AsyncClient
) -> None:
    async with database.transaction() as data:
        project = await data.threads.one(console)
    assert project is not None
    work = (await threads.open(project.project_id, "Count cars", None)).id
    about = await threads.enter(work, "Count them.")
    run_id = await threads.enter(console, "What the threads say.")
    async with database.transaction() as data:
        for reason, text in (
            (NoticeReason.ASKS, "Which ones?"),
            (NoticeReason.FINISHED, "There are 12."),
        ):
            await data.notices.add(NewNotice(run_id, work, about, reason, text))
        told = await data.notices.of_run(run_id)
        assert await data.notices.of_run(about) == []
    assert [one.text for one in told] == ["Which ones?", "There are 12."]
    assert {(one.thread, one.short, one.opened_by) for one in told} == {
        ("Count cars", "count-cars", Author.PERSON)
    }
    (run,) = (await api.get(f"/api/threads/{console}/runs")).json()
    assert [(one["reason"], one["run_id"]) for one in run["notices"]] == [
        ("asks", str(about)),
        ("finished", str(about)),
    ]


async def test_a_note_is_written_anew_and_removed(
    database: Database, console: UUID
) -> None:
    async with database.transaction() as data:
        await data.notes.write(console, "plan", "One.", Author.COORDINATOR)
        await data.notes.write(console, "goals", "Two.", Author.COORDINATOR)
        await data.notes.write(console, "plan", "Three.", Author.PERSON)
    async with database.transaction() as data:
        every = await data.notes.every(console)
        assert [(one.name, one.text, one.written_by) for one in every] == [
            ("goals", "Two.", Author.COORDINATOR),
            ("plan", "Three.", Author.PERSON),
        ]
        assert await data.notes.one(console, "plan") == every[1]
        assert await data.notes.remove(console, "plan")
        assert not await data.notes.remove(console, "plan")
        assert await data.notes.one(console, "plan") is None


@pytest.mark.parametrize(
    "answer", [Done(text="Thread cars is open."), NotAllowed(reason="No such thread.")]
)
async def test_an_answer_is_read_back_as_it_was(
    answer: ConsoleAnswer, database: Database, threads: Threads, console: UUID
) -> None:
    run_id = await threads.enter(console, "a task")
    async with database.transaction() as data:
        (agent,) = await data.agents.of_run(run_id)
        await data.answered.add(agent.id, 2, "a", answer)
    async with database.transaction() as data:
        assert await data.answered.one(agent.id, 2, "a") == answer
        assert await data.answered.one(agent.id, 3, "a") is None
