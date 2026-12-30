"""The requests that are about the memory."""

from __future__ import annotations

from uuid import UUID

from pydantic import TypeAdapter

from agent_xt_client.connection import Connection
from agent_xt_common.messaging.memory import PointKind
from agent_xt_common.points import Point, PointPage, PointWithOriginals
from agent_xt_common.states import PointState

_POINTS = TypeAdapter(list[Point])


class MemoryRequests(Connection):
    """Reads the points of the memory."""

    async def points(self, run_id: UUID) -> list[Point]:
        """Return the points that the agents of a run kept, the oldest first."""
        return _POINTS.validate_json(
            await self._ask("GET", f"/api/runs/{run_id}/points")
        )

    async def points_of_thread(self, thread_id: UUID) -> list[Point]:
        """Return the points that the runs of a thread left, the oldest first."""
        return _POINTS.validate_json(
            await self._ask("GET", f"/api/threads/{thread_id}/points")
        )

    async def point(self, number: int) -> PointWithOriginals:
        """Return one point of the memory and what it was made from."""
        return PointWithOriginals.model_validate_json(
            await self._ask("GET", f"/api/points/{number}")
        )

    async def points_of_project(
        self,
        project_id: UUID,
        *,
        state: PointState | None = None,
        kind: PointKind | None = None,
        pinned: bool | None = None,
        thread_id: UUID | None = None,
        text: str = "",
        after: int | None = None,
        most: int = 20,
    ) -> PointPage:
        """Return points of a project, the newest first.

        ``thread_id`` is the thread in which they were found. Each word of ``text``
        stands in the point, in its reason or in what it rests on. The points before the
        point ``after`` follow it.
        """
        query: dict[str, str | int] = {"text": text, "most": most}
        given = {
            "state": state,
            "kind": kind,
            "pinned": pinned,
            "thread_id": thread_id,
            "after": after,
        }
        query |= {name: str(one) for name, one in given.items() if one is not None}
        path = f"/api/projects/{project_id}/points"
        return PointPage.model_validate_json(
            await self._ask("GET", path, None, **query)
        )
