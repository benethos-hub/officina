"""The requests that are about the memory."""

from __future__ import annotations

from uuid import UUID

from pydantic import TypeAdapter

from benethos_officina_client.connection import Connection, body_of, sent
from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.points import (
    ClearArchive,
    EntryChange,
    MemoryArchive,
    MemoryDirectory,
    NewEntry,
    NewNote,
    Point,
    PointDecision,
    PointPage,
    PointQuestion,
    PointReason,
    PointReturn,
    PointWithOriginals,
)
from benethos_officina_common.states import PointState

_POINTS = TypeAdapter(list[Point])
_QUESTIONS = TypeAdapter(list[PointQuestion])


class MemoryRequests(Connection):
    """Reads the points of the memory and decides on them."""

    async def points(
        self, run_id: UUID, *, after: int = 0, most: int | None = None
    ) -> list[Point]:
        """Return the points that the agents of a run kept, the oldest first.

        They are those behind the point ``after``, and all of them without ``most``.
        """
        return await self._points(f"/api/runs/{run_id}/points", after, most)

    async def points_of_thread(
        self, thread_id: UUID, *, after: int = 0, most: int | None = None
    ) -> list[Point]:
        """Return the points that the runs of a thread left, the oldest first.

        They are those behind the point ``after``, and all of them without ``most``.
        """
        return await self._points(f"/api/threads/{thread_id}/points", after, most)

    async def _points(self, path: str, after: int, most: int | None) -> list[Point]:
        query = {"after": after} | ({} if most is None else {"most": most})
        return _POINTS.validate_json(await self._ask("GET", path, None, **query))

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

    async def point_questions(
        self, project_id: UUID | None = None
    ) -> list[PointQuestion]:
        """Return the points that a person decides on, the oldest question first.

        They come from all projects or from one.
        """
        query = {} if project_id is None else {"project": str(project_id)}
        return _QUESTIONS.validate_json(
            await self._ask("GET", "/api/waiting/points", None, **query)
        )

    async def decide_on_point(self, number: int, decision: PointDecision) -> Point:
        """Take an offered point into the memory of its project, or leave it out."""
        path = f"/api/points/{number}/decision"
        return Point.model_validate_json(await self._ask("POST", path, sent(decision)))

    async def write_entry(self, project_id: UUID, new: NewEntry) -> Point:
        """Write an entry into the memory of a project. It is in use at once."""
        path = f"/api/projects/{project_id}/points"
        return Point.model_validate_json(await self._ask("POST", path, sent(new)))

    async def change_entry(self, number: int, change: EntryChange) -> Point:
        """Change the words, the kind or the pin of an entry in use."""
        answer = await self._ask("PATCH", f"/api/points/{number}", sent(change))
        return Point.model_validate_json(answer)

    async def block_point(self, number: int, reason: str = "") -> Point:
        """Keep a point of a project from every agent."""
        body = body_of(PointReason, reason=reason)
        answer = await self._ask("POST", f"/api/points/{number}/block", body)
        return Point.model_validate_json(answer)

    async def use_entry_again(
        self, number: int, reason: str = "", *, both_hold: bool = False
    ) -> Point:
        """Put a point to use that is out of date or was left out.

        Its ``entries`` are out of date then, unless both hold.
        """
        body = body_of(PointReturn, reason=reason, both_hold=both_hold)
        answer = await self._ask("POST", f"/api/points/{number}/use-again", body)
        return Point.model_validate_json(answer)

    async def memory_directory(self, project_id: UUID) -> MemoryDirectory:
        """Return what an agent gets of the entries of a project right now."""
        path = f"/api/projects/{project_id}/memory/directory"
        return MemoryDirectory.model_validate_json(await self._ask("GET", path))

    async def memory_archive(self, project_id: UUID) -> MemoryArchive:
        """Say how full the archives of a project are, and what a clearing removes."""
        path = f"/api/projects/{project_id}/memory/archive"
        return MemoryArchive.model_validate_json(await self._ask("GET", path))

    async def clear_memory_archive(
        self, project_id: UUID, wanted: ClearArchive
    ) -> MemoryArchive:
        """Remove points from the archives of a project. It cannot be undone."""
        path = f"/api/projects/{project_id}/memory/archive/clearing"
        answer = await self._ask("POST", path, sent(wanted))
        return MemoryArchive.model_validate_json(answer)

    async def notes(self, project_id: UUID) -> list[Point]:
        """Return the notes in use of the coordinator, the one changed last first."""
        path = f"/api/projects/{project_id}/notes"
        return _POINTS.validate_json(await self._ask("GET", path))

    async def write_note(self, project_id: UUID, text: str) -> Point:
        """Write a note for the coordinator. ``change_entry`` changes its text."""
        body = body_of(NewNote, text=text)
        answer = await self._ask("POST", f"/api/projects/{project_id}/notes", body)
        return Point.model_validate_json(answer)

    async def take_back_note(self, number: int, reason: str = "") -> Point:
        """Take back a note. It stays stored, and ``undo_decision`` brings it back."""
        body = body_of(PointReason, reason=reason)
        answer = await self._ask("POST", f"/api/points/{number}/take-back", body)
        return Point.model_validate_json(answer)

    async def undo_decision(self, number: int, reason: str = "") -> Point:
        """Take back the newest decision on a point of a project."""
        body = body_of(PointReason, reason=reason)
        answer = await self._ask("POST", f"/api/points/{number}/undo", body)
        return Point.model_validate_json(answer)
