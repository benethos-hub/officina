"""Read the runs with their agents and events, and what waits for a person."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query

from benethos_officina_common.api import Agent, Run, WaitingForPerson
from benethos_officina_common.lists import HeldLine
from benethos_officina_common.stored_events import Event
from benethos_officina_server.domain.runs.reading import Reader, UnknownRunError
from benethos_officina_server.web.answers import (
    agent_sent,
    event_sent,
    held_line_sent,
    run_sent,
    waiting_sent,
)
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.live import After

_UNKNOWN_RUN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown run"}}

Limit = Annotated[int, Query(ge=1, le=1000)]
RunsInPage = Annotated[int | None, Query(ge=1, le=200)]
# How many runs come when the request does not say it.
_RUNS_IN_PAGE = 100


def add_run_routes(app: FastAPI, reader: Reader) -> None:
    """Add the requests that read runs and what waits in them."""

    @app.get("/api/runs", responses=_UNKNOWN_RUN)
    async def list_runs(
        by: By,
        project: UUID | None = None,
        at_work: bool = False,
        after: UUID | None = None,
        most: RunsInPage = None,
    ) -> list[Run]:
        """List the runs, the newest first, without those of the chats of others.

        `project` leaves those of a project. `at_work` leaves out those that wait in a
        line or have ended. `after` is the id of the last run that the reader has. Those
        that were entered before it follow. Without `most` at most 100 come, and with
        `at_work` all of them. A run that writes the directory of a memory is in no
        list. It is read under its own address.
        """
        if most is None and not at_work:
            most = _RUNS_IN_PAGE
        try:
            runs = await reader.runs(
                project, at_work=at_work, by=by, after=after, most=most
            )
        except UnknownRunError:
            raise HTTPException(404, "There is no run with this id.") from None
        return [run_sent(run) for run in runs]

    @app.get("/api/runs/{run_id}", responses=_UNKNOWN_RUN)
    async def read_run(run_id: UUID, by: By) -> Run:
        try:
            return run_sent(await reader.run(run_id, by=by))
        except UnknownRunError:
            raise HTTPException(404, "There is no run with this id.") from None

    @app.get("/api/runs/{run_id}/agents", responses=_UNKNOWN_RUN)
    async def list_agents(run_id: UUID, by: By) -> list[Agent]:
        await read_run(run_id, by)
        return [agent_sent(agent) for agent in await reader.agents(run_id)]

    @app.get("/api/runs/{run_id}/events", responses=_UNKNOWN_RUN)
    async def list_events(
        run_id: UUID, by: By, after: After = 0, limit: Limit = 100
    ) -> list[Event]:
        await read_run(run_id, by)
        stored = await reader.events(run_id, after, limit)
        return [event_sent(one) for one in stored]

    @app.get("/api/waiting")
    async def list_what_waits(
        by: By, project: UUID | None = None
    ) -> list[WaitingForPerson]:
        """List every question and every command that waits for a person.

        Those of the chats of others are left out. `project` leaves those of a project.
        """
        return [waiting_sent(one) for one in await reader.waiting(project, by=by)]

    @app.get("/api/waiting/lines")
    async def list_held_lines(project: UUID | None = None) -> list[HeldLine]:
        """List every thread whose line is held while runs wait in it.

        A person or the coordinator of the project lets it go on. No agent waits there.
        `project` leaves those of a project.
        """
        return [held_line_sent(one) for one in await reader.held_lines(project)]
