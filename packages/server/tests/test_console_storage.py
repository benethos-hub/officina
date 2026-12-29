"""What the console of a project needs is stored and read back."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError

from agent_xt_common.messaging.console import (
    AskConsole,
    ConsoleAnswer,
    Done,
    ListNotes,
    ListThreads,
)
from agent_xt_common.messaging.tree import NotAllowed
from agent_xt_common.states import (
    Author,
    HeldFor,
    NoticeReason,
    ThreadKind,
)
from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.projects.console import new_console
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.shared.records import NewNotice


async def test_a_project_has_one_console(database: Database, console: UUID) -> None:
    async with database.transaction() as data:
        thread = await data.threads.one(console)
    assert thread is not None
    assert (thread.kind, thread.opened_by) == (ThreadKind.CONSOLE, Author.SERVER)
    with pytest.raises(IntegrityError):
        async with database.transaction() as data:
            await data.threads.add(
                replace(new_console(thread.project_id), short="another")
            )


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
        call = AskConsole(
            agent_id=agent.id, turn=1, step=2, call_id="a", request=ListThreads()
        )
        assert await data.answered.one(call) is None
        await data.answered.add(call, answer)
    async with database.transaction() as data:
        assert await data.answered.one(call) == (True, answer)
        other = call.model_copy(update={"request": ListNotes()})
        assert await data.answered.one(other) == (False, answer)
        assert await data.answered.one(call.model_copy(update={"step": 3})) is None
