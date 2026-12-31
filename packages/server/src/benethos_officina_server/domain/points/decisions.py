"""Change points of the memory and keep who did it and why."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from benethos_officina_common.messaging.memory import FindingOutcome, PointKind
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.points.pins import characters_over
from benethos_officina_server.shared.memory import NewChange, Point
from benethos_officina_server.shared.records import Agent


@dataclass(frozen=True, kw_only=True)
class Decision:
    """Who decides something about points, and why.

    What it does with several points belongs together. An undo takes all of it back.
    """

    by: PointAuthor
    # The user, when a person decides.
    by_id: UUID | None = None
    agent_id: UUID | None = None
    run_id: UUID | None = None
    reason: str = ""
    id: UUID = field(default_factory=uuid4)

    def step(
        self, number: int, what: PointChange, before: dict[str, Any] | None = None
    ) -> NewChange:
        """Say what it did with one point. ``before`` holds the fields as they were."""
        return NewChange(
            point_id=number,
            decision=self.id,
            what=what,
            by=self.by,
            by_id=self.by_id,
            agent_id=self.agent_id,
            run_id=self.run_id,
            reason=self.reason,
            before=before or {},
        )


def by_coordinator(agent: Agent, reason: str = "") -> Decision:
    """Return what the coordinator of a project decides in a run of its console."""
    return Decision(
        by=PointAuthor.COORDINATOR,
        agent_id=agent.id,
        run_id=agent.run_id,
        reason=reason,
    )


def first_outcome(kind: PointKind) -> FindingOutcome | None:
    """Return the outcome of a point that has a kind anew. Only a finding has one."""
    return FindingOutcome.OPEN if kind == PointKind.FINDING else None


async def set_fields(
    data: Transaction, decision: Decision, point: Point, what: PointChange, **new: Any
) -> None:
    """Change fields of a point and keep how they were."""
    before = {name: getattr(point, name) for name in new}
    await data.points.change(decision.step(point.id, what, before), new)


async def put_to_use(
    data: Transaction,
    decision: Decision,
    entry: Point,
    *,
    text: str | None = None,
    line: str | None = None,
    kind: PointKind | None = None,
    replaces: Collection[Point] = (),
) -> None:
    """Put an entry of a project to use, one that was offered or one from before.

    The entries that it replaces lose their place to it. When one of them was pinned,
    this one is pinned, as long as it fits.
    """
    for old in replaces:
        await lose_place(data, decision, old, replaced_by=entry.id)
    new: dict[str, Any] = {"state": PointState.IN_USE, "for_person": False}
    new |= {"replaced_by": None}
    new |= {} if text is None else {"text": text}
    new |= {} if line is None else {"line": line}
    if kind is not None and kind != entry.kind:
        new |= {"kind": kind, "outcome": first_outcome(kind), "outcome_reason": ""}
    if any(one.pinned for one in replaces):
        new["pinned"] = await characters_over(data, entry, **new) is None
    await set_fields(data, decision, entry, PointChange.PUT_TO_USE, **new)


async def question_is_gone(data: Transaction, point: Point) -> None:
    """Let the next run of the console hear that a question of it is settled.

    ``point`` is as it was before. The question of an open offer ends with the offer.
    """
    if point.question is not None and point.state == PointState.OFFERED:
        await data.points.tell([point.id], None)


async def lose_place(
    data: Transaction, decision: Decision, entry: Point, replaced_by: int | None = None
) -> None:
    """Take an entry of a project out of use, since another holds or it is wrong.

    The point of the thread that it was made from loses its place with it. Otherwise the
    later runs of that thread would go on reading it.
    """
    replaced = replaced_by is not None
    what = PointChange.REPLACED if replaced else PointChange.OUT_OF_DATE
    new = {"state": PointState.OUT_OF_DATE, "replaced_by": replaced_by}
    fields: dict[str, Any] = {**new, "pinned": False, "for_person": False}
    await set_fields(data, decision, entry, what, **fields)
    await question_is_gone(data, entry)
    if (below := await _in_its_thread(data, entry)) is not None:
        await set_fields(data, decision, below, what, **new)


async def block(data: Transaction, decision: Decision, entry: Point) -> None:
    """Keep an entry from every agent, and the point of its thread with it."""
    new = {"state": PointState.BLOCKED}
    what = PointChange.BLOCKED
    fields: dict[str, Any] = {**new, "pinned": False, "for_person": False}
    await set_fields(data, decision, entry, what, **fields)
    await question_is_gone(data, entry)
    if (below := await _in_its_thread(data, entry)) is not None:
        await set_fields(data, decision, below, what, **new)


async def _in_its_thread(data: Transaction, entry: Point) -> Point | None:
    """Return the point in use of a thread that an entry was made from."""
    if entry.made_from is None:
        return None
    below = await data.points.lock(entry.made_from)
    if below is None or below.level != PointLevel.THREAD:
        return None
    return below if below.state == PointState.IN_USE else None
