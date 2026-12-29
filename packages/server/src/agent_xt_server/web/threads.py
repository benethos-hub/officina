"""The requests for the threads and the line of their runs."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from agent_xt_common.api import NewRunOfThread, NewThread, Run, RunOfThread, Thread
from agent_xt_server.domain.projects.projects import UnknownProjectError
from agent_xt_server.domain.projects.threads import (
    ConsoleError,
    ProjectArchivedError,
    ShortTakenError,
    ThreadClosedError,
    Threads,
    UnknownThreadError,
)
from agent_xt_server.domain.runs.reading import Reader
from agent_xt_server.web.actions import refuse_unknown_type
from agent_xt_server.web.answers import run_of_thread_sent, run_sent, thread_sent
from agent_xt_server.web.origin import refuse_other_sites
from agent_xt_server.web.projects import UNKNOWN_PROJECT, unknown_project

_CHANGES = [Depends(refuse_other_sites)]
_UNKNOWN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown thread"}}


def add_thread_routes(app: FastAPI, reader: Reader, threads: Threads) -> None:
    """Add the requests that read and change threads."""

    @app.get("/api/projects/{project_id}/threads", responses=UNKNOWN_PROJECT)
    async def list_threads(project_id: UUID) -> list[Thread]:
        with _refuse():
            return [thread_sent(one) for one in await threads.of_project(project_id)]

    @app.post(
        "/api/projects/{project_id}/threads",
        status_code=201,
        dependencies=_CHANGES,
        responses=UNKNOWN_PROJECT
        | {409: {"description": "The project takes no such thread"}},
    )
    async def open_thread(project_id: UUID, new: NewThread) -> Thread:
        with _refuse():
            return thread_sent(await threads.open(project_id, new.title, new.short))

    @app.get("/api/threads/{thread_id}", responses=_UNKNOWN)
    async def read_thread(thread_id: UUID) -> Thread:
        with _refuse():
            return thread_sent(await threads.one(thread_id))

    @app.post(
        "/api/threads/{thread_id}/close",
        dependencies=_CHANGES,
        responses=_UNKNOWN | {409: {"description": "The thread is the console"}},
    )
    async def close_thread(thread_id: UUID) -> Thread:
        """Close a thread. The runs that wait in it still have their turn.

        The console of a project stays open.
        """
        with _refuse():
            return thread_sent(await threads.close(thread_id))

    @app.post(
        "/api/threads/{thread_id}/go-on", dependencies=_CHANGES, responses=_UNKNOWN
    )
    async def let_line_go_on(thread_id: UUID) -> Thread:
        """Let the runs go on behind one that failed or was stopped."""
        with _refuse():
            return thread_sent(await threads.go_on(thread_id))

    _add_routes_of_line(app, reader, threads)


def _add_routes_of_line(app: FastAPI, reader: Reader, threads: Threads) -> None:
    @app.get("/api/threads/{thread_id}/runs", responses=_UNKNOWN)
    async def list_runs_of_thread(thread_id: UUID) -> list[RunOfThread]:
        with _refuse():
            return [run_of_thread_sent(one) for one in await threads.runs(thread_id)]

    @app.post(
        "/api/threads/{thread_id}/runs",
        status_code=201,
        dependencies=_CHANGES,
        responses=_UNKNOWN | {409: {"description": "The thread takes no such run"}},
    )
    async def enter_run(thread_id: UUID, new: NewRunOfThread) -> Run:
        """Enter a run at the end of the line. It waits when another one works.

        It also waits when the line is held, unless the line goes on with it. The
        console always goes on, and it takes no type.
        """
        with _refuse(), refuse_unknown_type():
            run_id = await threads.enter(
                thread_id, new.task, new.type, go_on=new.let_line_go_on
            )
        return run_sent(await reader.run(run_id))


@contextmanager
def _refuse() -> Iterator[None]:
    """Refuse what the threads do not take, with a reason."""
    try:
        yield
    except UnknownProjectError:
        raise unknown_project() from None
    except UnknownThreadError:
        raise HTTPException(404, "There is no thread with this id.") from None
    except ShortTakenError:
        raise HTTPException(
            409, "Another thread of the project has this short form."
        ) from None
    except ProjectArchivedError:
        raise HTTPException(409, "The project is archived. It takes no task.") from None
    except ThreadClosedError:
        raise HTTPException(409, "The thread is closed.") from None
    except ConsoleError as error:
        raise HTTPException(409, str(error)) from None
