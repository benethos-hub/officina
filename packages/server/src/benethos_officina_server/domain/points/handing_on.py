"""At its end a run hands the points of its first agent on.

Those of a run of the console go to the project, and all others to the thread.
"""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messaging.memory import FindingOutcome, PointKind
from benethos_officina_common.states import (
    PointAuthor,
    PointChange,
    PointLevel,
    PointState,
    ThreadKind,
)
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.points.decisions import (
    Decision,
    question_is_gone,
    set_fields,
)
from benethos_officina_server.domain.points.offering import enter_own
from benethos_officina_server.shared.memory import NewPoint, Point
from benethos_officina_server.shared.records import Run


def goes_up(point: Point) -> bool:
    """Say whether an agent hands a point up when it ends.

    A note stays with its agent. What was wrong in a settled finding is mended. One that
    was dropped goes up, so that a later reviewer does not bring it up again.
    """
    if point.kind == PointKind.NOTE or point.outcome == FindingOutcome.SETTLED:
        return False
    return point.state == PointState.IN_USE


async def hand_on(
    data: Transaction, run: Run, root_id: UUID, *, finished: bool
) -> None:
    """Put the points that the first agent of a run holds one level higher.

    That happens at every end of a run. ``finished`` says that it neither failed nor was
    stopped. The run, its thread and its project are locked.
    """
    thread = None if run.thread_id is None else await data.threads.one(run.thread_id)
    if thread is None:
        return
    if not finished and await data.steps.last_number(root_id) == 0:
        # Its agent read nothing. So a later run of the console is told the same.
        await data.points.take_back_told(run.id)
    points = [one for one in await data.points.of_agent(root_id) if goes_up(one)]
    if thread.kind == ThreadKind.CONSOLE:
        project = await data.projects.one(thread.project_id)
        if project is not None:
            # A run that folds reads summaries, and there is nobody whom it could ask.
            in_use = finished and run.folds_to is None
            await enter_own(data, project, run, points, in_use=in_use)
        return
    decision = Decision(by=PointAuthor.SERVER, run_id=run.id)
    for point in points:
        await _hand_on(data, run, point, decision)


async def _hand_on(
    data: Transaction, run: Run, point: Point, decision: Decision
) -> None:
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
            line=point.line,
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
        await data.points.note(decision.step(one, PointChange.HANDED_ON))
    if corrected is not None and gets_there and corrected.state == PointState.IN_USE:
        new = {"state": PointState.OUT_OF_DATE, "replaced_by": number}
        await set_fields(data, decision, corrected, PointChange.REPLACED, **new)
        await withdraw(data, decision, corrected)


async def withdraw(data: Transaction, decision: Decision, point: Point) -> None:
    """Take back the offer of a point of a thread that nobody decided on yet.

    The point lost its place, or it is a finding that needs nobody any more.
    """
    for one in await data.points.made_from([point.id]):
        if one.level == PointLevel.PROJECT and one.state == PointState.OFFERED:
            new = {"state": PointState.OUT_OF_DATE, "for_person": False}
            await set_fields(data, decision, one, PointChange.OUT_OF_DATE, **new)
            await question_is_gone(data, one)
