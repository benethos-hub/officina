"""Points are stored with what was done with them, and read back as they were."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from benethos_officina_common.messaging.console import Done
from benethos_officina_common.messaging.memory import (
    AskMemory,
    Evidence,
    FindingOutcome,
    PointKind,
    SearchMemory,
)
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.shared.memory import NewChange, NewPoint

FILE = Evidence(sort="file", text="fees.py:12")


def _of_project(project_id: UUID, text: str = "The fee is rounded up.") -> NewPoint:
    return NewPoint(
        level=PointLevel.PROJECT,
        project_id=project_id,
        kind=PointKind.FACT,
        text=text,
        evidence=(FILE,),
    )


async def _project_of(database: Database, console: UUID) -> UUID:
    async with database.transaction() as data:
        thread = await data.threads.one(console)
    assert thread is not None
    return thread.project_id


async def test_each_level_holds_its_own_points(
    database: Database, threads: Threads, console: UUID
) -> None:
    run_id = await threads.enter(console, "a task")
    project_id = await _project_of(database, console)
    async with database.transaction() as data:
        (agent,) = await data.agents.of_run(run_id)
        of_agent = NewPoint(
            level=PointLevel.AGENT,
            project_id=project_id,
            thread_id=console,
            agent_id=agent.id,
            turn=1,
            kind=PointKind.FINDING,
            text="Nobody tests the fee.",
            reason="It was wrong once.",
            evidence=(FILE, Evidence(sort="words", text="the task")),
            outcome=FindingOutcome.OPEN,
            found_by=agent.id,
        )
        first = await data.points.add(of_agent)
        of_thread = NewPoint(
            level=PointLevel.THREAD,
            project_id=project_id,
            thread_id=console,
            kind=PointKind.FINDING,
            text="The fee has no test.",
            outcome=FindingOutcome.OPEN,
            found_by=agent.id,
            made_from=first,
        )
        second = await data.points.add(of_thread)
        third = await data.points.add(_of_project(project_id))
    async with database.transaction() as data:
        (own,) = await data.points.of_agent(agent.id)
        (handed_on,) = await data.points.of_thread(console)
        (entry,) = await data.points.of_project(project_id)
    assert (own.id, handed_on.id, entry.id) == (first, second, third)
    assert own.evidence == of_agent.evidence
    assert (own.kind, own.outcome) == (PointKind.FINDING, FindingOutcome.OPEN)
    assert (own.state, own.pinned) == (PointState.IN_USE, False)
    assert (handed_on.made_from, handed_on.found_by) == (first, agent.id)
    assert (entry.agent_id, entry.thread_id) == (None, None)


async def test_a_change_keeps_what_was_there_before(
    database: Database, console: UUID
) -> None:
    project_id = await _project_of(database, console)
    decision, user_id = uuid4(), uuid4()
    async with database.transaction() as data:
        number = await data.points.add(_of_project(project_id))
        await data.points.change(
            NewChange(
                point_id=number,
                decision=decision,
                what=PointChange.REWORDED,
                by=PointAuthor.PERSON,
                by_id=user_id,
                reason="It was unclear.",
                before={"text": "The fee is rounded up.", "evidence": (FILE,)},
            ),
            {"text": "A fee is rounded up to a whole euro.", "evidence": ()},
        )
    async with database.transaction() as data:
        point = await data.points.lock(number)
        (change,) = await data.points.changes_of(number)
        assert await data.points.one(number + 1) is None
    assert point is not None
    assert (point.text, point.evidence) == ("A fee is rounded up to a whole euro.", ())
    assert (change.what, change.by) == (PointChange.REWORDED, PointAuthor.PERSON)
    assert (change.decision, change.reason) == (decision, "It was unclear.")
    assert change.before == {"text": "The fee is rounded up.", "evidence": (FILE,)}


async def test_the_size_of_a_point_counts_each_of_its_texts_in_bytes(
    database: Database, console: UUID
) -> None:
    project_id = await _project_of(database, console)
    new = NewPoint(
        level=PointLevel.PROJECT,
        project_id=project_id,
        kind=PointKind.FINDING,
        text="Two cafés.",
        line="For the map.",
        reason="One is new.",
        outcome=FindingOutcome.OPEN,
        outcome_reason="Nobody drew it.",
    )
    # The evidence is an empty list.
    texts = [new.text, new.line, new.reason, new.outcome_reason, "[]"]
    async with database.transaction() as data:
        number = await data.points.add(new)
        (before,) = await data.archives.every(project_id)
        asks = NewChange(
            point_id=number,
            decision=uuid4(),
            what=PointChange.ASKED,
            by=PointAuthor.SERVER,
            reason="It is not clear.",
            before={"question": None},
        )
        await data.points.change(asks, {"question": "Is it a café?"})
        (after,) = await data.archives.every(project_id)
    assert before.size == sum(len(one.encode()) for one in texts)
    added = ["Is it a café?", asks.reason, '{"question": null}']
    assert after.size - before.size == sum(len(one.encode()) for one in added)


async def test_a_change_of_no_point_is_refused(database: Database) -> None:
    change = NewChange(
        point_id=1,
        decision=uuid4(),
        what=PointChange.BLOCKED,
        by=PointAuthor.SERVER,
        before={},
    )
    with pytest.raises(IntegrityError, match="point_changes_point_id_fkey"):
        async with database.transaction() as data:
            await data.points.note(change)


async def test_an_answer_of_the_memory_is_read_back(
    database: Database, threads: Threads, console: UUID
) -> None:
    run_id = await threads.enter(console, "a task")
    async with database.transaction() as data:
        (agent,) = await data.agents.of_run(run_id)
        call = AskMemory(
            agent_id=agent.id,
            turn=1,
            step=2,
            call_id="a",
            request=SearchMemory(words="fee"),
        )
        await data.answered.add(call, Done(text="Nothing fits."))
        assert await data.answered.one(call) == (True, Done(text="Nothing fits."))
