"""What a person does with the memory of a project."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from agent_xt_common.messaging.memory import PointKind
from agent_xt_common.states import PointAuthor, PointChange, PointLevel, PointState
from agent_xt_server.data.storage.database import Database, Transaction
from agent_xt_server.domain.memory.decided import what_was_decided
from agent_xt_server.domain.memory.errors import PointRefusedError
from agent_xt_server.domain.memory.own import refuse_long_text, refuse_secrets
from agent_xt_server.domain.memory.stories import UnknownPointError
from agent_xt_server.domain.points.decisions import Decision, put_to_use, set_fields
from agent_xt_server.domain.points.offering import entries_to_replace
from agent_xt_server.domain.runs.live import Change, Live
from agent_xt_server.shared.memory import Point

__all__ = [
    "MemoryByPerson",
    "PointRefusedError",
    "UnknownPointError",
    "Verdict",
]


@dataclass(frozen=True, kw_only=True)
class Verdict:
    """What a person says about a point that was offered."""

    answer: Literal["take", "leave"]
    reason: str = ""
    # The words and the kind of the entry, when they are not those of the point.
    text: str | None = None
    kind: PointKind | None = None
    # Whether the entries that it would replace hold beside it.
    both_hold: bool = False


class MemoryByPerson:
    """Does at once what a person wants. No run is started for it.

    Each request raises ``UnknownPointError``, or ``PointRefusedError`` with the reason.
    """

    def __init__(self, database: Database, live: Live) -> None:
        self._database = database
        self._live = live

    async def decide(self, number: int, verdict: Verdict) -> None:
        """Take an offered point into the memory of its project, or leave it out."""
        refuse_secrets([verdict.text or "", verdict.reason])
        async with self._database.transaction() as data:
            offer = await _of_project(data, number)
            if offer.state != PointState.OFFERED:
                raise PointRefusedError(
                    await what_was_decided(data, offer, to_person=True)
                )
            decision = Decision(by=PointAuthor.PERSON, reason=verdict.reason)
            if verdict.answer == "leave":
                new = {"state": PointState.LEFT_OUT, "for_person": False}
                await set_fields(data, decision, offer, PointChange.LEFT_OUT, **new)
            else:
                await _take(data, decision, offer, verdict)
            # The next run of the console hears of what the coordinator asked.
            await data.points.tell([offer.id], None)
        self._live.put(Change("memory", project_id=offer.project_id))


async def _take(
    data: Transaction, decision: Decision, offer: Point, verdict: Verdict
) -> None:
    refuse_long_text(verdict.kind or offer.kind, verdict.text or offer.text)
    entries = [] if verdict.both_hold else await entries_to_replace(data, offer)
    await put_to_use(
        data,
        decision,
        offer,
        text=verdict.text,
        kind=verdict.kind,
        replaces=[one for one in entries if one.state == PointState.IN_USE],
    )


async def _of_project(data: Transaction, number: int) -> Point:
    """Lock a point of a project, with the project before it."""
    found = await data.points.one(number)
    if found is None:
        raise UnknownPointError(str(number))
    if found.level != PointLevel.PROJECT or found.project_id is None:
        raise PointRefusedError(f"Point {number} is not one of a project.")
    # The end of a run and the coordinator take the project first as well.
    project = await data.projects.lock(found.project_id)
    if project is None or project.archived_at is not None:
        raise PointRefusedError("The project is in the archive.")
    point = await data.points.lock(number)
    if point is None:
        raise UnknownPointError(str(number))
    return point
