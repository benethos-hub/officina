"""The request that sums up the conversation of a console."""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from benethos_officina_common.api import NewCompaction, Run
from benethos_officina_server.domain.console.by_person import (
    ConsoleByPerson,
    FoldRefusedError,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.runs.reading import Reader
from benethos_officina_server.web.actions import refuse_unknown_type
from benethos_officina_server.web.answers import run_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.projects import UNKNOWN_PROJECT, unknown_project


def add_console_routes(app: FastAPI, reader: Reader, console: ConsoleByPerson) -> None:
    """Add the request that a person makes beside writing to the console."""

    @app.post(
        "/api/projects/{project_id}/console/fold",
        status_code=201,
        dependencies=[Depends(refuse_other_sites)],
        responses=UNKNOWN_PROJECT
        | {409: {"description": "A run works or waits, or nothing is left to sum up"}},
    )
    async def fold_conversation(project_id: UUID, wish: NewCompaction, by: By) -> Run:
        """Enter a run that sums up the conversation of the console between two runs.

        It does so also when the summaries of the runs are short.
        """
        try:
            with refuse_unknown_type():
                run_id = await console.fold(project_id, wish.keep, by=by)
        except UnknownProjectError:
            raise unknown_project() from None
        except FoldRefusedError as error:
            raise HTTPException(409, str(error)) from None
        return run_sent(await reader.run(run_id))
