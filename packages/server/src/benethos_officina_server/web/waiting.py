"""Read what waits for a person. Each kind is a list of its own."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI

from benethos_officina_common.lists import HeldLine, PausedForPerson, WaitingResult
from benethos_officina_common.runs import WaitingForPerson
from benethos_officina_server.domain.runs.reading import Reader
from benethos_officina_server.web.answers import (
    held_line_sent,
    pause_sent,
    waiting_result_sent,
    waiting_sent,
)
from benethos_officina_server.web.asking import By


def add_waiting_routes(app: FastAPI, reader: Reader) -> None:
    """Add the requests that read what waits for a person."""

    @app.get("/api/waiting")
    async def list_what_waits(
        by: By, project: UUID | None = None
    ) -> list[WaitingForPerson]:
        """List every question and every command that waits for the user.

        Who lets the agents of a project work answers a question. A command is for the
        owner of the project alone. Those of the chats of others are left out. `project`
        leaves those of a project.
        """
        return [waiting_sent(one) for one in await reader.waiting(project, by=by)]

    @app.get("/api/waiting/lines")
    async def list_held_lines(by: By, project: UUID | None = None) -> list[HeldLine]:
        """List every thread whose line is held while runs wait in it.

        The user can let each of them go on. So can the coordinator of its project. No
        agent waits there. `project` leaves those of a project.
        """
        return [held_line_sent(one) for one in await reader.held_lines(project, by=by)]

    @app.get("/api/waiting/results")
    async def list_waiting_results(
        by: By, project: UUID | None = None
    ) -> list[WaitingResult]:
        """List every result on which the user decides. No run waits there.

        The coordinator checked one, and a person closes its thread with it or without
        it. Or somebody took one, and it is not at the Git server of its project, or not
        in the branch that threads start from. `bring-in` asks for that one once more.
        `project` leaves those of a project.
        """
        found = await reader.waiting_results(project, by=by)
        return [waiting_result_sent(one) for one in found]

    @app.get("/api/waiting/pauses")
    async def list_waiting_pauses(
        by: By, project: UUID | None = None
    ) -> list[PausedForPerson]:
        """List every paused agent that waits for the user.

        Money, a key or the model is the reason. An agent whose provider is away goes on
        by itself and is not here. Those of the chats of others are left out. `project`
        leaves those of a project.
        """
        return [pause_sent(one) for one in await reader.waiting_pauses(project, by=by)]
