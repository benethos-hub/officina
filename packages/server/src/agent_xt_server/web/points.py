"""The requests that read the memory."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from typing import Annotated, Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Path

from agent_xt_common.points import (
    AgentOfPoint,
    Point,
    PointStep,
    PointWithOriginals,
)
from agent_xt_server.domain.memory.stories import (
    Change,
    Origin,
    PointStories,
    Story,
    UnknownPointError,
    UnknownRunError,
)

# The largest number that the database can hold.
PointId = Annotated[int, Path(ge=1, le=2**63 - 1)]


def add_point_routes(app: FastAPI, stories: PointStories) -> None:
    """Add the requests that read points."""

    @app.get(
        "/api/runs/{run_id}/points", responses={404: {"description": "Unknown run"}}
    )
    async def list_points_of_run(run_id: UUID) -> list[Point]:
        """List the points of all agents of a run, the oldest first.

        Those that the level above left, that were taken back or that nobody decided on
        are among them.
        """
        try:
            found = await stories.of_run(run_id)
        except UnknownRunError:
            raise HTTPException(404, "There is no run with this id.") from None
        return [Point(**_fields(one)) for one in found]

    @app.get("/api/points/{number}", responses={404: {"description": "Unknown point"}})
    async def read_point(number: PointId) -> PointWithOriginals:
        """Read one point and what it was made from, down to the first one."""
        try:
            first, *others = await stories.one(number)
        except UnknownPointError:
            raise HTTPException(404, "There is no point with this number.") from None
        originals = [Point(**_fields(one)) for one in others]
        return PointWithOriginals(**_fields(first), originals=originals)


def _fields(story: Story) -> dict[str, Any]:
    point = story.point
    return {name: value for name, value in asdict(point).items()} | {
        "evidence": list(point.evidence),
        "agent": _agent(story.agents, point.agent_id),
        "found_by": _agent(story.agents, point.found_by),
        "above": story.above,
        "taken_in_as": story.taken_in_as,
        "steps": [_step(story.agents, one) for one in story.changes],
    }


def _step(agents: Mapping[UUID, Origin], change: Change) -> PointStep:
    return PointStep(
        decision=change.decision,
        what=change.what,
        by=change.by,
        agent=_agent(agents, change.agent_id),
        run_id=change.run_id,
        reason=change.reason,
        words_before=change.before.get("text"),
        time=change.time,
    )


def _agent(agents: Mapping[UUID, Origin], agent_id: UUID | None) -> AgentOfPoint | None:
    one = None if agent_id is None else agents.get(agent_id)
    if one is None:
        return None
    return AgentOfPoint(
        id=one.id, type=one.agent, run_id=one.run_id, place=one.place, thread=one.thread
    )
