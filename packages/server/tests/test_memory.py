"""An agent marks points in its own memory, changes them and takes them back."""

from __future__ import annotations

from typing import Any

import pytest

from benethos_officina_common.descriptions.agent_types import (
    AgentType,
)
from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.console import Done
from benethos_officina_common.messaging.memory import (
    ChangePoint,
    Evidence,
    FindingOutcome,
    MarkPoint,
    PointKind,
    TakeBackPoint,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.memory.errors import PointRefusedError
from benethos_officina_server.domain.memory.own import PointLimits, mark
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.shared.memory import NewPoint, Point
from given_messages import given

FILE = Evidence(sort="file", text="fees.py:12")


@pytest.fixture
def catalog(memory_types: list[AgentType]) -> Catalog:
    partner = memory_types[0].model_copy(update={"name": "chat-partner"})
    return Catalog([*memory_types, partner])


def _mark(**fields: Any) -> MarkPoint:
    known = {
        "point_kind": PointKind.FACT,
        "text": "The fee is rounded up.",
        "reason": "Two tests depend on it.",
        "evidence": (FILE,),
        "corrects": None,
    }
    return given(MarkPoint, **known | fields)


def _change(point: int, **fields: Any) -> ChangePoint:
    given = {"text": None, "reason": None, "evidence": None}
    return ChangePoint(point=point, **given | fields)


async def _point(database: Database, number: int) -> Point:
    async with database.transaction() as data:
        point = await data.points.one(number)
    assert point is not None
    return point


async def test_an_agent_marks_a_point(marking: Any, database: Database) -> None:
    number = await marking.mark(point_kind=PointKind.FINDING)
    point = await _point(database, number)
    assert (point.level, point.agent_id) == (PointLevel.AGENT, marking.root)
    assert (point.found_by, point.turn) == (marking.root, 1)
    assert point.project_id is not None
    assert point.thread_id is not None
    assert (point.text, point.evidence) == ("The fee is rounded up.", (FILE,))
    assert (point.state, point.outcome) == (PointState.IN_USE, FindingOutcome.OPEN)
    async with database.transaction() as data:
        (change,) = await data.points.changes_of(number)
    assert (change.what, change.by) == (PointChange.MARKED, PointAuthor.AGENT)
    assert (change.agent_id, change.run_id) == (marking.root, marking.family.run_id)


async def test_the_same_call_marks_once(
    marking: Any, memory: Memory, database: Database
) -> None:
    call = marking.call(_mark())
    answer = await memory.ask(call)
    assert await memory.ask(call) == answer
    other = call.model_copy(update={"request": _mark(text="Another one.")})
    assert await memory.ask(other) == NotAllowed(reason="Another call has the same id.")
    async with database.transaction() as data:
        assert len(await data.points.of_agent(marking.root)) == 1


async def test_a_call_of_an_older_turn_does_nothing(marking: Any) -> None:
    assert await marking.ask(_mark(), turn=2) == TurnOver()


async def test_a_turn_and_the_kinds_have_limits(marking: Any) -> None:
    reason = await marking.refused(_mark(point_kind=PointKind.QUESTION))
    assert reason.startswith("This kind is not in use. Take one of: decision, fact,")
    first = await marking.mark()
    await marking.mark()
    await marking.mark()
    assert "3 points in this turn" in await marking.refused(_mark())
    # One that was taken back counts too.
    await marking.ask(TakeBackPoint(point=first, reason=""))
    assert "3 points in this turn" in await marking.refused(_mark())
    child = await marking.spawn("all")
    await marking.mark(child)


async def test_a_point_is_worded_anew_and_keeps_its_earlier_words(
    marking: Any, database: Database
) -> None:
    number = await marking.mark()
    await marking.ask(_change(number, text="A fee is rounded up to a whole euro."))
    await marking.ask(_change(number, reason="", evidence=()))
    point = await _point(database, number)
    assert point.text == "A fee is rounded up to a whole euro."
    assert (point.reason, point.evidence) == ("", ())
    async with database.transaction() as data:
        _, first, second = await data.points.changes_of(number)
    assert first.before == {"text": "The fee is rounded up."}
    assert second.before == {"reason": "Two tests depend on it.", "evidence": (FILE,)}


async def test_a_change_that_does_not_fit_is_refused(marking: Any) -> None:
    number = await marking.mark()
    same = _change(number, text="The fee is rounded up.")
    assert "Nothing would change" in await marking.refused(same)
    long = "a" * 601
    reason = await marking.refused(_change(number, text=long))
    assert reason.startswith("A point has at most 600 characters.")
    note = await marking.old_note()
    assert isinstance(await marking.ask(_change(note, text=long)), Done)


async def test_a_point_is_taken_back_and_stays_stored(
    marking: Any, database: Database
) -> None:
    number = await marking.mark()
    await marking.ask(TakeBackPoint(point=number, reason="It was the other file."))
    assert (await _point(database, number)).state == PointState.TAKEN_BACK
    async with database.transaction() as data:
        *_, last = await data.points.changes_of(number)
    assert (last.what, last.reason) == (
        PointChange.TAKEN_BACK,
        "It was the other file.",
    )
    for request in (TakeBackPoint(point=number, reason=""), _change(number, text="a")):
        assert "not in use any more" in await marking.refused(request)


async def test_nobody_changes_a_point_of_another_agent(
    marking: Any, database: Database
) -> None:
    """Neither the parent, nor a child, nor one beside it. The answer tells nothing."""
    child, beside = await marking.spawn("all"), await marking.spawn("all")
    of_root, of_child = await marking.mark(), await marking.mark(child)
    unknown = of_child + 1_000
    for number, others in (
        (of_root, [child, beside]),
        (of_child, [marking.root, beside]),
    ):
        for other in others:
            for request in (
                _change(number, text="Something else."),
                TakeBackPoint(point=number, reason=""),
            ):
                reason = await marking.refused(request, other)
                missing = request.model_copy(update={"point": unknown})
                same = await marking.refused(missing, other)
                assert reason == same.replace(str(unknown), str(number))
        assert (await _point(database, number)).text == "The fee is rounded up."


async def test_an_agent_corrects_what_it_reads_above_it(
    marking: Any, database: Database
) -> None:
    of_root = await marking.mark()
    root = await _point(database, of_root)
    async with database.transaction() as data:
        of_project = await data.points.add(
            NewPoint(
                level=PointLevel.PROJECT,
                project_id=root.project_id,
                kind=PointKind.FACT,
                text="The fee is never rounded.",
            )
        )
        offered = await data.points.add(
            NewPoint(
                level=PointLevel.PROJECT,
                project_id=root.project_id,
                kind=PointKind.FACT,
                text="Nobody decided on this.",
                state=PointState.OFFERED,
            )
        )
    reach = {"all": [of_root, of_project], "parent": [of_root], "own": []}
    for kind, readable in reach.items():
        agent = await marking.spawn(kind)
        own = await marking.mark(agent)
        unknown = own + 1_000
        for number in {of_root, of_project, offered, own, unknown} - {*readable}:
            reason = await marking.refused(_mark(corrects=number), agent)
            assert reason.startswith(f"You read no point {number} above you")
        for number in readable:
            made = await marking.mark(agent, corrects=number)
            assert (await _point(database, made)).corrects == number
            # The other point stays as it was.
            assert (await _point(database, number)).state == PointState.IN_USE


async def test_a_type_without_a_memory_or_a_tool_marks_nothing(
    marking: Any,
) -> None:
    agent = await marking.spawn("none")
    reason = "Your type does not do this with the memory."
    assert await marking.refused(_mark(), agent) == reason


async def test_an_agent_of_a_chat_marks_nothing(
    chats: Chats, work: Any, database: Database
) -> None:
    """Its type has no memory. A chat has no project that could keep a point."""
    chat = await chats.begin("How many cars?")
    (agent,) = await (await work((await chats.runs(chat.id))[-1].id)).agents()
    assert agent.type.memory == "none"
    async with database.transaction() as data:
        with pytest.raises(PointRefusedError, match="without a project"):
            await mark(data, agent, _mark(), PointLimits())


@pytest.mark.parametrize("field", ["text", "reason", "evidence"])
async def test_a_text_with_the_form_of_a_secret_is_refused(
    field: str, marking: Any, database: Database
) -> None:
    secret = "glpat-" + "Ab1" * 8
    words = f"The token is {secret}"
    given: Any = (Evidence(sort="words", text=words),) if field == "evidence" else words
    number = await marking.mark()
    for request in (_mark(**{field: given}), _change(number, **{field: given})):
        reason = await marking.refused(request)
        assert "a token of GitLab" in reason
        assert secret not in reason
    back = TakeBackPoint(point=number, reason=words)
    assert "a token of GitLab" in await marking.refused(back)
    assert (await _point(database, number)).text == "The fee is rounded up."
