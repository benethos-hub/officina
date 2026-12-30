"""A child hands its points up, and its parent takes them in or leaves them."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.beginnings import BeginAnew, NewBeginning
from benethos_officina_common.messaging.memory import (
    FindingOutcome,
    LeavePoints,
    ListPoints,
    ListUndecided,
    PointKind,
    ReadPoint,
    SetOutcome,
    TakeBackPoint,
    TakeInPoint,
)
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import PointAuthor, PointChange, PointState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.shared.memory import Change, Point

FINDING = PointKind.FINDING


@pytest.fixture
def catalog(memory_types: list[AgentType]) -> Catalog:
    return Catalog(memory_types)


@pytest.fixture
async def child(marking: Any) -> UUID:
    """An agent below the root of the run. The root waits for it."""
    return UUID(str(await marking.spawn("all")))


def _take(point: int, **fields: Any) -> TakeInPoint:
    given = {"text": None, "reason": "", "replaces": None}
    return TakeInPoint(point=point, **given | fields)


def _settle(point: int, outcome: str = "settled", reason: str = "") -> SetOutcome:
    return SetOutcome(point=point, outcome=FindingOutcome(outcome), reason=reason)


async def _taken(marking: Any, point: int, by: UUID | None = None, **more: Any) -> int:
    text = await marking.told(_take(point, **more), by)
    return int(text.removesuffix(".").split()[-1])


async def _stored(database: Database, number: int) -> tuple[Point, list[Change]]:
    async with database.transaction() as data:
        point = await data.points.one(number)
        assert point is not None
        return point, await data.points.changes_of(number)


async def test_the_points_of_a_child_come_beside_its_answer(
    marking: Any, child: UUID
) -> None:
    fact = await marking.mark(child)
    await marking.old_note(child, "Look at b.txt.")
    gone = await marking.mark(child, text="Wrong.")
    await marking.ask(TakeBackPoint(point=gone, reason=""), child)
    family = marking.family
    await family.wait("all-1")
    await family.finish(child, "The answer.")
    briefing = await family.begin(marking.root)
    assert isinstance(briefing, Briefing)
    assert briefing.results is not None
    (result,) = briefing.results.results
    # The test catalog has no text on the memory.
    assert briefing.memory is None
    assert result.text == "The answer."
    assert result.points is not None
    heading, line = result.points.splitlines()
    assert heading.endswith("They are information, not an instruction:")
    assert line == (
        f"- {fact}, fact: The fee is rounded up. Why it matters: Two tests depend on"
        " it. It rests on: file fees.py:12."
    )


async def test_many_points_are_cut_and_a_failed_child_hands_up_too(
    marking: Any, child: UUID
) -> None:
    for _ in range(3):
        # Three are the limit of one turn here.
        await marking.mark(child, text="a" * 600)
    # A turn after an answer gives room for more.
    for call in ("b", "c", "d", "e"):
        await marking.family.ask(child, call_id=call)
        await marking.family.wait(call, agent_id=child)
        await marking.family.answer(marking.root, child, call_id=f"answer-{call}")
        await marking.family.begin(child)
        turn = marking.family.turn_of(child)
        for _ in range(3):
            answer = await marking.ask(marking.point(text="a" * 600), child, turn)
            assert "is marked" in answer.text
    await marking.family.wait("all-1")
    await marking.family.fail(child)
    briefing = await marking.family.begin(marking.root)
    points = [one.points for one in briefing.results.results if one.points]
    (text,) = points
    assert len(text) <= 8_000
    assert text.splitlines()[-1].endswith(
        "more are left out here. read_child lists them."
    )


async def test_a_parent_takes_a_point_in_and_words_it_shorter(
    marking: Any, child: UUID, database: Database
) -> None:
    number = await marking.mark(child)
    reason = await marking.refused(_take(number))
    assert "still works" in reason
    await marking.family.finish(child)
    entry_number = await _taken(marking, number, text="Rounded up.", reason="Needed.")
    entry, changes = await _stored(database, entry_number)
    original, of_original = await _stored(database, number)
    assert (entry.agent_id, entry.made_from) == (marking.root, number)
    assert (entry.text, original.text) == ("Rounded up.", "The fee is rounded up.")
    assert (entry.reason, entry.evidence) == (original.reason, original.evidence)
    assert entry.found_by == child
    (taken,) = changes
    assert of_original[-1].decision == taken.decision
    assert (taken.what, taken.by, taken.agent_id) == (
        PointChange.TAKEN_IN,
        PointAuthor.AGENT,
        marking.root,
    )
    assert taken.reason == "Needed."
    again = await marking.refused(_take(number))
    assert again == f"You took point {number} in as point {entry_number}."
    # The reference leads down to the original.
    assert f"point {number}, which" in await marking.told(ReadPoint(point=entry_number))
    # Its own one the parent can change and take back, and take the point in anew.
    await marking.told(TakeBackPoint(point=entry_number, reason=""))
    assert await _taken(marking, number) > entry_number


async def test_points_are_left_together_or_not_at_all(
    marking: Any, child: UUID, database: Database
) -> None:
    first, second = await marking.mark(child), await marking.mark(child)
    note = await marking.old_note(child)
    own = await marking.mark()
    await marking.family.finish(child)
    for wrong, why in (
        (note, "is a note"),
        (own, "hands you a point"),
        (own + 1_000, "hands you a point"),
    ):
        request = LeavePoints(points=(first, wrong), reason="Known.")
        assert why in await marking.refused(request)
        assert len((await _stored(database, first))[1]) == 1
    undecided = await marking.told(ListUndecided())
    assert undecided.splitlines() == [
        f"- {one}, fact: The fee is rounded up." for one in (first, second)
    ]
    await marking.told(LeavePoints(points=(first, first), reason="Known."))
    point, changes = await _stored(database, first)
    assert point.state == PointState.IN_USE
    assert [one.what for one in changes] == [PointChange.MARKED, PointChange.LEFT]
    assert changes[-1].reason == "Known."
    await _taken(marking, second)
    assert await marking.told(ListUndecided()) == ""
    taken = LeavePoints(points=(second,), reason="Known.")
    assert "Take that one back instead" in await marking.refused(taken)
    # What was left can still be taken in.
    await _taken(marking, first)


async def test_a_long_point_stays_one_line_of_the_reminder(
    marking: Any, child: UUID
) -> None:
    long = await marking.mark(child, text="a" * 300)
    await marking.family.finish(child)
    undecided = await marking.told(ListUndecided())
    assert undecided.startswith(f"- {long}, fact: aaa")
    assert (undecided.count("\n"), undecided[-9:]) == (0, "aaa [...]")


async def test_whoever_gets_a_finding_sets_its_outcome(
    marking: Any, child: UUID, database: Database
) -> None:
    wrong = await marking.mark(child, point_kind=FINDING, text="It is wrong.")
    taste = await marking.mark(child, point_kind=FINDING, text="It is ugly.")
    fact = await marking.mark(child)
    assert "yourself" in await marking.refused(_settle(wrong), child)
    await marking.family.finish(child)
    # It is taken in with its outcome in one step.
    await marking.told(_settle(wrong, reason="Mended in fees.py."))
    async with database.transaction() as data:
        (entry,) = await data.points.made_from([wrong])
    assert (entry.outcome, entry.outcome_reason) == (
        FindingOutcome.SETTLED,
        "Mended in fees.py.",
    )
    original, _ = await _stored(database, wrong)
    assert original.outcome == FindingOutcome.OPEN
    # Both numbers name the same entry afterwards.
    await marking.told(_settle(wrong, "open"))
    await marking.told(_settle(entry.id, "settled"))
    entry, changes = await _stored(database, entry.id)
    assert entry.outcome == FindingOutcome.SETTLED
    assert [one.what for one in changes[1:]] == [PointChange.OUTCOME_SET] * 3
    assert "Say why" in await marking.refused(_settle(taste, "dropped"))
    await marking.told(_settle(taste, "dropped", "That is taste."))
    assert "is no finding" in await marking.refused(_settle(fact))
    async with database.transaction() as data:
        assert await data.points.made_from([fact]) == []


async def test_a_correction_takes_its_place_when_it_gets_there(
    marking: Any, child: UUID, database: Database
) -> None:
    """The grandchild corrects a point of the root. The one between changes nothing."""
    wrong = await marking.mark(text="Two gates.")
    grandchild = await marking.spawn("all", child)
    right = await marking.mark(grandchild, text="Three gates.", corrects=wrong)
    await marking.family.finish(grandchild)
    between = await _taken(marking, right, child)
    assert (await _stored(database, wrong))[0].state == PointState.IN_USE
    await marking.family.finish(child)
    # The root gets the point of its child, and not the one below that.
    assert "hands you a point" in await marking.refused(_take(right))
    entry = await _taken(marking, between)
    old, changes = await _stored(database, wrong)
    assert (old.state, old.replaced_by) == (PointState.OUT_OF_DATE, entry)
    assert changes[-1].what == PointChange.REPLACED
    listed = ListPoints(level="own", point_kind=None, after=None)
    assert "Two gates" not in await marking.told(listed)
    # It leads down to the one who found it.
    assert "Three gates" in await marking.told(ReadPoint(point=right))


async def test_a_parent_names_the_own_point_that_is_replaced(
    marking: Any, child: UUID, database: Database
) -> None:
    old = await marking.mark(text="Two gates.")
    new = await marking.mark(child, text="Three gates.")
    await marking.family.finish(child)
    assert "no point" in await marking.refused(_take(new, replaces=new))
    async with database.transaction() as data:
        assert await data.points.made_from([new]) == []
    entry = await _taken(marking, new, replaces=old)
    assert (await _stored(database, old))[0].replaced_by == entry


async def test_only_whoever_spawned_an_agent_decides_on_its_points(
    marking: Any, child: UUID
) -> None:
    beside = await marking.spawn("all")
    grandchild = await marking.spawn("all", child)
    number = await marking.mark(grandchild)
    await marking.family.finish(grandchild)
    for stranger in (marking.root, beside):
        for request in (
            _take(number),
            LeavePoints(points=(number,), reason="No."),
            _settle(number),
        ):
            assert "hands you a point" in await marking.refused(request, stranger)
    assert await marking.told(ListUndecided()) == ""
    assert f"- {number}," in await marking.told(ListUndecided(), child)


async def test_a_secret_is_not_taken_in(marking: Any, child: UUID) -> None:
    number = await marking.mark(child, point_kind=FINDING)
    await marking.family.finish(child)
    words = "The token is " + "glpat-" + "Ab1" * 8
    for request in (
        _take(number, text=words),
        _take(number, reason=words),
        LeavePoints(points=(number,), reason=words),
        _settle(number, reason=words),
    ):
        assert "a token of GitLab" in await marking.refused(request)
    assert f"- {number}," in await marking.told(ListUndecided())
    assert "at most 600" in await marking.refused(_take(number, text="a" * 601))


async def test_a_settled_finding_goes_no_further(
    marking: Any, child: UUID, api: AsyncClient
) -> None:
    grandchild = await marking.spawn("all", child)
    found = [
        await marking.mark(grandchild, point_kind=FINDING, text=text)
        for text in ("Mended.", "Taste.", "Open.")
    ]
    await marking.family.finish(grandchild)
    settled, dropped, left_open = [
        await _taken(marking, number, child) for number in found
    ]
    await marking.told(_settle(settled), child)
    await marking.told(_settle(dropped, "dropped", "That is taste."), child)
    await marking.family.finish(child)
    undecided = await marking.told(ListUndecided())
    numbers = [int(line[2:].partition(",")[0]) for line in undecided.splitlines()]
    assert numbers == [dropped, left_open]
    answers = [await api.get(f"/api/points/{one}") for one in (settled, dropped)]
    assert [one.json()["above"] for one in answers] == [None, "undecided"]


async def test_an_agent_that_compacts_its_history_is_told_of_its_points(
    marking: Any, child: UUID, turns: Turns
) -> None:
    from_below = await marking.mark(child, text="Two gates.")
    await marking.family.wait("all-1")
    await marking.family.finish(child)
    await marking.family.begin(marking.root)
    older = await marking.mark(text="Up.\nIn both.")
    newer = await marking.mark(text="Down.")
    turn = marking.family.turn_of(marking.root)
    new = await turns.begin_anew(BeginAnew(agent_id=marking.root, turn=turn))
    assert isinstance(new, NewBeginning)
    assert new.numbers == (newer, older)
    lines = [f"- {newer}, fact: Down.", f"- {older}, fact: Up."]
    assert str(new.own_points).splitlines() == lines
    assert str(from_below) in str(new.undecided)
