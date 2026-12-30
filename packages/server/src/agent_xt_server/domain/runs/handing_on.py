"""At its end a run hands the points of its first agent on to its thread."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from agent_xt_common.messaging.memory import FindingOutcome, PointKind
from agent_xt_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
    ThreadKind,
)
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.shared.memory import NewChange, NewPoint, Point
from agent_xt_server.shared.records import Run


def goes_up(point: Point) -> bool:
    """Say whether an agent hands a point up when it ends.

    A note stays with its agent. What was wrong in a settled finding is mended. One that
    was dropped goes up, so that a later reviewer does not bring it up again.
    """
    if point.kind == PointKind.NOTE or point.outcome == FindingOutcome.SETTLED:
        return False
    return point.state == PointState.IN_USE


async def hand_on(data: Transaction, run: Run, root_id: UUID) -> None:
    """Put the points that the first agent of a run holds into the memory of its thread.

    That happens at every end of a run. The run and its thread are locked. A console
    keeps no points of its own.
    """
    thread = None if run.thread_id is None else await data.threads.one(run.thread_id)
    if thread is None or thread.kind == ThreadKind.CONSOLE:
        return
    decision = uuid4()
    for point in await data.points.of_agent(root_id):
        if goes_up(point):
            await _hand_on(data, run, point, decision)


async def _hand_on(data: Transaction, run: Run, point: Point, decision: UUID) -> None:
    """Make a point of the thread out of one, and take out the one that it corrects."""
    corrected = None
    if point.corrects is not None:
        corrected = await data.points.lock(point.corrects)
    gets_there = (
        corrected is not None
        and corrected.level == PointLevel.THREAD
        and corrected.thread_id == run.thread_id
    )
    number = await data.points.add(
        NewPoint(
            level=PointLevel.THREAD,
            project_id=point.project_id,
            thread_id=run.thread_id,
            kind=point.kind,
            text=point.text,
            reason=point.reason,
            evidence=point.evidence,
            outcome=point.outcome,
            outcome_reason=point.outcome_reason,
            found_by=point.found_by,
            made_from=point.id,
            # What it corrects in the project it still corrects there.
            corrects=None if gets_there else point.corrects,
        )
    )
    for one in (point.id, number):
        await data.points.note(_by_server(run, one, PointChange.HANDED_ON, decision))
    if corrected is not None and gets_there and corrected.state == PointState.IN_USE:
        before = {"state": corrected.state, "replaced_by": None}
        gone = _by_server(run, corrected.id, PointChange.REPLACED, decision, before)
        await data.points.change(
            gone, {"state": PointState.OUT_OF_DATE, "replaced_by": number}
        )


def _by_server(
    run: Run,
    number: int,
    what: PointChange,
    decision: UUID,
    before: dict[str, Any] | None = None,
) -> NewChange:
    return NewChange(
        point_id=number,
        decision=decision,
        what=what,
        by=PointAuthor.SERVER,
        run_id=run.id,
        before=before or {},
    )
