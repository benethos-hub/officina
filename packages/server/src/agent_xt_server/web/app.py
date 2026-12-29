"""The application that answers the web interface."""

from __future__ import annotations

from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agent_xt_server.domain.live import Live
from agent_xt_server.domain.questions import (
    NoQuestionError,
    Questions,
    UnknownAskerError,
)
from agent_xt_server.domain.reading import Reader, UnknownRunError
from agent_xt_server.domain.runs import Runs
from agent_xt_server.web.live import After, add_live_routes
from agent_xt_server.web.models import Agent, Answer, Event, NewRun, Run
from agent_xt_server.web.origin import refuse_other_sites

_UNKNOWN_RUN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown run"}}

Limit = Annotated[int, Query(ge=1, le=1000)]


def create_app(
    reader: Reader,
    runs: Runs,
    questions: Questions,
    live: Live,
    *,
    host: str = "127.0.0.1",
) -> FastAPI:
    """Build the application. ``host`` is the name it is reached under."""
    app = FastAPI(
        title="agent-xt server",
        version="0",
        openapi_url="/api/openapi.json",
        # These pages load scripts from another server.
        docs_url=None,
        redoc_url=None,
    )
    # A page of another site can point its own name at this machine. The
    # server has no login, so it answers under its own names only.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", host]
    )

    @app.get("/api/runs")
    async def list_runs() -> list[Run]:
        return [Run.of(run) for run in await reader.runs()]

    @app.post("/api/runs", status_code=201, dependencies=[Depends(refuse_other_sites)])
    async def start_run(new: NewRun) -> Run:
        return Run.of(await reader.run(await runs.start(new.task)))

    @app.get("/api/runs/{run_id}", responses=_UNKNOWN_RUN)
    async def read_run(run_id: UUID) -> Run:
        try:
            return Run.of(await reader.run(run_id))
        except UnknownRunError:
            raise HTTPException(404, "There is no run with this id.") from None

    @app.get("/api/runs/{run_id}/agents", responses=_UNKNOWN_RUN)
    async def list_agents(run_id: UUID) -> list[Agent]:
        await read_run(run_id)
        return [Agent.of(agent) for agent in await reader.agents(run_id)]

    @app.get("/api/runs/{run_id}/events", responses=_UNKNOWN_RUN)
    async def list_events(
        run_id: UUID, after: After = 0, limit: Limit = 100
    ) -> list[Event]:
        await read_run(run_id)
        stored = await reader.events(run_id, after, limit)
        return [Event.of(one) for one in stored]

    @app.post(
        "/api/agents/{agent_id}/answer",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown agent"},
            409: {"description": "No question waits for a person"},
        },
    )
    async def answer_agent(agent_id: UUID, answer: Answer) -> None:
        try:
            await questions.answer_as_person(agent_id, answer.answer)
        except UnknownAskerError:
            raise HTTPException(404, "There is no agent with this id.") from None
        except NoQuestionError:
            raise HTTPException(
                409, "The agent has no question that waits for a person."
            ) from None

    add_live_routes(app, reader, live)
    return app


def describe() -> dict[str, Any]:
    """Return the OpenAPI description. It needs no database."""
    reader = cast(Reader, None)
    return create_app(
        reader, cast(Runs, None), cast(Questions, None), Live(reader)
    ).openapi()
