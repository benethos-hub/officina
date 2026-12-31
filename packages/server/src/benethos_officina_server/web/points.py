"""The requests that read the memory."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Path, Query

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.points import (
    AgentOfPoint,
    DirectoryBySubject,
    LineOfEntry,
    MemoryDirectory,
    Point,
    PointPage,
    PointsByKind,
    PointsByState,
    PointsInPage,
    PointStep,
    PointWithOriginals,
    SubjectOfMemory,
)
from benethos_officina_common.states import PointState
from benethos_officina_common.texts import Name
from benethos_officina_server.domain.memory import errors
from benethos_officina_server.domain.memory.by_subject import DirectoryNow
from benethos_officina_server.domain.memory.stories import (
    Change,
    Origin,
    PointStories,
    Story,
    StoryPage,
    UnknownPointError,
    UnknownRunError,
    WantedPoints,
)
from benethos_officina_server.domain.projects.projects import (
    Projects,
    UnknownProjectError,
)
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.web.answers import user_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.projects import unknown_project
from benethos_officina_server.web.threads import refuse_with_reason

# The largest number that the database can hold.
MAX_NUMBER = 2**63 - 1
PointId = Annotated[int, Path(ge=1, le=MAX_NUMBER)]


@dataclass(frozen=True)
class PointFilters:
    """What a point has to be. `thread_id` is the thread in which it was found.

    Each word of `text` stands in the point, in its reason or in what it rests on.
    """

    state: PointState | None = None
    kind: PointKind | None = None
    pinned: bool | None = None
    thread_id: UUID | None = None
    text: Annotated[Name, Query()] = ""


# The points of a run and of a thread come by age. Without them the list is whole.
AfterPoint = Annotated[int, Query(ge=0, le=MAX_NUMBER)]
MostPoints = Annotated[PointsInPage | None, Query()]


def add_point_routes(
    app: FastAPI, stories: PointStories, threads: Threads, projects: Projects
) -> None:
    """Add the requests that read points."""

    @app.get(
        "/api/runs/{run_id}/points", responses={404: {"description": "Unknown run"}}
    )
    async def list_points_of_run(
        run_id: UUID, by: By, after: AfterPoint = 0, most: MostPoints = None
    ) -> list[Point]:
        """List the points of all agents of a run, the oldest first.

        Those that the level above left, that were taken back or that nobody decided on
        are among them. `after` is the number of the last point that the reader has.
        When as many come as `most` says, more can follow.
        """
        try:
            found = await stories.of_run(run_id, after=after, most=most, by=by)
        except UnknownRunError:
            raise HTTPException(404, "There is no run with this id.") from None
        return [Point(**point_fields(one)) for one in found]

    @app.get(
        "/api/threads/{thread_id}/points",
        responses={404: {"description": "Unknown thread"}},
    )
    async def list_points_of_thread(
        thread_id: UUID, after: AfterPoint = 0, most: MostPoints = None
    ) -> list[Point]:
        """List the points of a thread, the oldest first.

        Each run adds those of its first agent at its end. One whose place another one
        took is among them. `after` is the number of the last point that the reader has.
        When as many come as `most` says, more can follow.
        """
        with refuse_with_reason():
            await threads.one(thread_id)
        found = await stories.of_thread(thread_id, after=after, most=most)
        return [Point(**point_fields(one)) for one in found]

    @app.get(
        "/api/projects/{project_id}/points",
        responses={404: {"description": "Unknown project"}},
    )
    async def page_points_of_project(
        project_id: UUID,
        filters: Annotated[PointFilters, Depends()],
        after: Annotated[int | None, Query(ge=1, le=MAX_NUMBER)] = None,
        most: PointsInPage = 20,
    ) -> PointPage:
        """List the points of a project, the newest first.

        They are what threads offered, with those in use and those that are out of date,
        left out or blocked. `after` is the number of the last point that the reader
        has. The points before it follow.
        """
        try:
            await projects.one(project_id)
        except UnknownProjectError:
            raise unknown_project() from None
        fields: dict[str, Any] = asdict(filters)
        wanted = WantedPoints(**fields)
        page = await stories.of_project(project_id, wanted, after=after, most=most)
        return _page(page)

    @app.get(
        "/api/projects/{project_id}/memory/directory",
        responses={404: {"description": "Unknown project"}},
    )
    async def read_memory_directory(project_id: UUID) -> MemoryDirectory:
        """Say what an agent gets of the entries of a project right now.

        It is what an agent would get whose type reads the memory of the project. The
        lines of the points of a thread are not among them.
        """
        try:
            now = await stories.directory(project_id)
        except errors.UnknownProjectError:
            raise unknown_project() from None
        directory = now.directory
        return MemoryDirectory(
            lines=[
                LineOfEntry(
                    id=one.point.id,
                    kind=one.point.kind,
                    outcome=one.point.outcome,
                    line=one.says,
                )
                for one in directory.lines
            ],
            size=directory.size,
            most=directory.most,
            left_out=len(directory.left_out),
            whole=len(directory.whole),
            by_subject=_by_subject(now),
            out_of_use=list(directory.out_of_use),
            being_written=now.being_written,
            failed_run_id=now.failed_run_id,
        )

    @app.get("/api/points/{number}", responses={404: {"description": "Unknown point"}})
    async def read_point(number: PointId, by: By) -> PointWithOriginals:
        """Read one point and what it was made from, down to the first one."""
        try:
            whole = await stories.one(number, by=by)
        except UnknownPointError:
            raise HTTPException(404, "There is no point with this number.") from None
        return PointWithOriginals(
            **point_fields(whole.story),
            originals=[Point(**point_fields(one)) for one in whole.originals],
            entries=[Point(**point_fields(one)) for one in whole.entries],
        )


def _by_subject(now: DirectoryNow) -> DirectoryBySubject | None:
    written, writer = now.directory.by_subject, now.writer
    if written is None or writer is None:
        return None
    return DirectoryBySubject(
        text=written.text,
        subjects=[SubjectOfMemory(**asdict(one)) for one in written.subjects],
        written_at=written.written_at,
        run_id=written.run_id,
        model=writer.type.model,
        input_tokens=writer.input_tokens,
        output_tokens=writer.output_tokens,
    )


def _page(page: StoryPage) -> PointPage:
    by_state, by_kind = page.chosen.by_state, page.chosen.by_kind
    return PointPage(
        points=[Point(**point_fields(one)) for one in page.stories],
        older=page.chosen.older,
        pinned_characters=page.pinned_characters,
        by_state=PointsByState(
            **{name: by_state[PointState(name)] for name in PointsByState.model_fields}
        ),
        by_kind=PointsByKind(
            **{name: by_kind[PointKind(name)] for name in PointsByKind.model_fields}
        ),
    )


def point_fields(story: Story) -> dict[str, Any]:
    point = story.point
    return {name: value for name, value in asdict(point).items()} | {
        "evidence": list(point.evidence),
        "agent": _agent(story.agents, point.agent_id),
        "found_by": _agent(story.agents, point.found_by),
        "above": story.above,
        "taken_in_as": story.taken_in_as,
        "took_place_of": list(story.took_place_of),
        "work_missing": story.work_missing,
        "characters": story.characters,
        "steps": [_step(story.agents, one) for one in story.changes],
    }


def _step(agents: Mapping[UUID, Origin], change: Change) -> PointStep:
    return PointStep(
        decision=change.decision,
        what=change.what,
        by=change.by,
        by_user=user_sent(change.by_user),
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
        id=one.id,
        type=one.agent,
        run_id=one.run_id,
        place=one.place,
        thread_id=one.thread_id,
        thread=one.thread,
    )
