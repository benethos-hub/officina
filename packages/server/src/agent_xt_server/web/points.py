"""The requests that read the memory."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Path, Query

from agent_xt_common.messaging.memory import PointKind
from agent_xt_common.points import (
    AgentOfPoint,
    OpenPoint,
    Point,
    PointDecision,
    PointPage,
    PointQuestion,
    PointsByKind,
    PointsByState,
    PointsInPage,
    PointStep,
    PointWithOriginals,
)
from agent_xt_common.states import PointState
from agent_xt_common.texts import Name
from agent_xt_server.domain.memory import questions
from agent_xt_server.domain.memory.by_person import (
    MemoryByPerson,
    PointRefusedError,
    Verdict,
)
from agent_xt_server.domain.memory.stories import (
    Change,
    Origin,
    PointStories,
    Story,
    StoryPage,
    UnknownPointError,
    UnknownRunError,
    WantedPoints,
)
from agent_xt_server.domain.projects.projects import Projects, UnknownProjectError
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.web.origin import refuse_other_sites
from agent_xt_server.web.projects import unknown_project
from agent_xt_server.web.threads import refuse_with_reason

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


def add_point_routes(
    app: FastAPI, stories: PointStories, threads: Threads, projects: Projects
) -> None:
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

    @app.get(
        "/api/threads/{thread_id}/points",
        responses={404: {"description": "Unknown thread"}},
    )
    async def list_points_of_thread(thread_id: UUID) -> list[Point]:
        """List the points of a thread, the oldest first.

        Each run adds those of its first agent at its end. One whose place another one
        took is among them.
        """
        with refuse_with_reason():
            await threads.one(thread_id)
        return [Point(**_fields(one)) for one in await stories.of_thread(thread_id)]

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

    @app.get("/api/points/{number}", responses={404: {"description": "Unknown point"}})
    async def read_point(number: PointId) -> PointWithOriginals:
        """Read one point and what it was made from, down to the first one."""
        try:
            first, *others = await stories.one(number)
        except UnknownPointError:
            raise HTTPException(404, "There is no point with this number.") from None
        originals = [Point(**_fields(one)) for one in others]
        return PointWithOriginals(**_fields(first), originals=originals)


def add_person_routes(
    app: FastAPI,
    stories: PointStories,
    waiting: questions.PointQuestions,
    memory: MemoryByPerson,
) -> None:
    """Add the requests with which a person decides on the memory of a project."""

    @app.get("/api/waiting/points")
    async def list_point_questions(project: UUID | None = None) -> list[PointQuestion]:
        """List the points for the memory of a project that a person decides on.

        No run waits for them. `project` leaves those of a project.
        """
        return [_question(one) for one in await waiting.every(project)]

    @app.post(
        "/api/points/{number}/decision",
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown point"},
            409: {"description": "It was decided already, or the words are refused"},
        },
    )
    async def decide_on_point(number: PointId, decision: PointDecision) -> Point:
        """Take an offered point into the memory of its project, or leave it out.

        The first decision holds. The entries in use that the question shows are out of
        date then, unless both hold.
        """
        verdict = Verdict(**decision.model_dump())
        with _refuse_with_reason():
            await memory.decide(number, verdict)
        return await _one(number)

    async def _one(number: int) -> Point:
        first, *_ = await stories.one(number)
        return Point(**_fields(first))


@contextmanager
def _refuse_with_reason() -> Iterator[None]:
    try:
        yield
    except UnknownPointError:
        raise HTTPException(404, "There is no point with this number.") from None
    except PointRefusedError as error:
        raise HTTPException(409, str(error)) from None


def _question(one: questions.PointQuestion) -> PointQuestion:
    points = [
        OpenPoint(
            **_fields(open_one.story),
            entries=[Point(**_fields(entry)) for entry in open_one.entries],
        )
        for open_one in one.points
    ]
    return PointQuestion(
        project_id=one.project_id,
        project=one.project,
        thread_id=one.thread_id,
        thread=one.thread,
        question=one.question,
        instructions=one.instructions,
        points=points,
        since=one.since,
    )


def _page(page: StoryPage) -> PointPage:
    by_state, by_kind = page.chosen.by_state, page.chosen.by_kind
    return PointPage(
        points=[Point(**_fields(one)) for one in page.stories],
        older=page.chosen.older,
        by_state=PointsByState(
            **{name: by_state[PointState(name)] for name in PointsByState.model_fields}
        ),
        by_kind=PointsByKind(
            **{name: by_kind[PointKind(name)] for name in PointsByKind.model_fields}
        ),
    )


def _fields(story: Story) -> dict[str, Any]:
    point = story.point
    return {name: value for name, value in asdict(point).items()} | {
        "evidence": list(point.evidence),
        "agent": _agent(story.agents, point.agent_id),
        "found_by": _agent(story.agents, point.found_by),
        "above": story.above,
        "taken_in_as": story.taken_in_as,
        "work_missing": story.work_missing,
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
        id=one.id,
        type=one.agent,
        run_id=one.run_id,
        place=one.place,
        thread_id=one.thread_id,
        thread=one.thread,
    )
