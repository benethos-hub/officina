"""The requests for the threads and the line of their runs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import FastAPI

from benethos_officina_common.runs import Run, RunOfThread
from benethos_officina_common.threads import (
    NewRunOfThread,
    NewThread,
    Thread,
    ThreadEnd,
)
from benethos_officina_server.domain.projects.results import (
    Results,
)
from benethos_officina_server.domain.projects.threads import (
    Threads,
)
from benethos_officina_server.domain.runs.reading import Reader
from benethos_officina_server.web.answers import (
    run_of_thread_sent,
    run_sent,
    thread_sent,
)
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.refusals import (
    UNKNOWN_PROJECT,
    refuse_threads,
    refuse_unknown_type,
    refuse_waiting_files,
)

_UNKNOWN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown thread"}}


def add_thread_routes(
    app: FastAPI, reader: Reader, threads: Threads, results: Results
) -> None:
    """Add the requests that read and change threads."""

    @app.get("/api/projects/{project_id}/threads", responses=UNKNOWN_PROJECT)
    async def list_threads(project_id: UUID) -> list[Thread]:
        with refuse_threads():
            return [thread_sent(one) for one in await threads.of_project(project_id)]

    @app.post(
        "/api/projects/{project_id}/threads",
        status_code=201,
        responses=UNKNOWN_PROJECT
        | {409: {"description": "The project takes no such thread"}},
    )
    async def open_thread(project_id: UUID, new: NewThread, by: By) -> Thread:
        with refuse_threads():
            return thread_sent(
                await threads.open(project_id, new.title, new.short, by=by)
            )

    @app.get("/api/threads/{thread_id}", responses=_UNKNOWN)
    async def read_thread(thread_id: UUID) -> Thread:
        with refuse_threads():
            return thread_sent(await threads.one(thread_id))

    @app.post(
        "/api/threads/{thread_id}/close",
        responses=_UNKNOWN
        | {
            409: {
                "description": "The thread is the console, its result is not final,"
                " or it is to be taken in an archived project"
            }
        },
    )
    async def close_thread(
        thread_id: UUID, by: By, end: ThreadEnd | None = None
    ) -> Thread:
        """Close a thread. The runs that wait in it still have their turn.

        Its result can be taken when no run of it works or waits, and not in an archived
        project. The console of a project stays open.
        """
        take_result = end is not None and end.take_result
        with refuse_threads():
            return thread_sent(
                await threads.close(thread_id, take_result=take_result, by=by)
            )

    @app.post(
        "/api/threads/{thread_id}/reopen",
        responses=_UNKNOWN | {409: {"description": "The thread stays closed"}},
    )
    async def reopen_thread(thread_id: UUID, by: By) -> Thread:
        """Open a closed thread again, so that it takes further tasks.

        No run begins with it. What was taken stays taken, and what a later run leaves
        has to be taken anew. The thread stays closed while its result is on its way,
        and in an archived project.
        """
        with refuse_threads():
            return thread_sent(await threads.open_again(thread_id, by=by))

    @app.post(
        "/api/threads/{thread_id}/bring-in",
        responses=_UNKNOWN | {409: {"description": "The result cannot be brought in"}},
    )
    async def bring_in(thread_id: UUID, by: By) -> Thread:
        """Bring the result of a closed thread into the branch that threads start from.

        In a project that names its Git server a request to merge is made there instead.
        Both can be asked again after they failed. A result that waits, is brought in or
        is requested stays as it is.
        """
        with refuse_threads():
            return thread_sent(await results.ask_again(thread_id, by=by))

    @app.post(
        "/api/threads/{thread_id}/leave-result",
        responses=_UNKNOWN | {409: {"description": "The result does not wait"}},
    )
    async def leave_result(thread_id: UUID, by: By) -> Thread:
        """Leave a result that did not arrive on the branch of its thread.

        It stays taken, and it waits for nobody any more. `bring-in` can still send it.
        """
        with refuse_threads():
            return thread_sent(await results.leave(thread_id, by=by))

    @app.post("/api/threads/{thread_id}/go-on", responses=_UNKNOWN)
    async def let_line_go_on(thread_id: UUID) -> Thread:
        """Let the runs go on behind one that failed or was stopped."""
        with refuse_threads():
            return thread_sent(await threads.go_on(thread_id))

    _add_routes_of_line(app, reader, threads)


def _add_routes_of_line(app: FastAPI, reader: Reader, threads: Threads) -> None:
    @app.get("/api/threads/{thread_id}/runs", responses=_UNKNOWN)
    async def list_runs_of_thread(thread_id: UUID) -> list[RunOfThread]:
        with refuse_threads():
            return [run_of_thread_sent(one) for one in await threads.runs(thread_id)]

    @app.post(
        "/api/threads/{thread_id}/runs",
        status_code=201,
        responses=_UNKNOWN | {409: {"description": "The thread takes no such run"}},
    )
    async def enter_run(thread_id: UUID, new: NewRunOfThread, by: By) -> Run:
        """Enter a run at the end of the line. It waits when another one works.

        It also waits when the line is held, unless the line goes on with it. The
        console always goes on, and it takes no type.
        """
        with refuse_threads(), refuse_unknown_type(), refuse_waiting_files():
            run_id = await threads.enter(
                thread_id,
                new.task,
                new.type,
                go_on=new.let_line_go_on,
                files=new.attachments,
                by=by,
            )
        return run_sent(await reader.run(run_id, by=by))
