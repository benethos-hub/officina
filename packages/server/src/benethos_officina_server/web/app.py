"""The application that answers the web interface."""

from __future__ import annotations

from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.body_limit import RequestBodyLimitMiddleware

from benethos_officina_common.api import Agent, Run, WaitingForPerson
from benethos_officina_common.lists import HeldLine
from benethos_officina_common.stored_events import Event
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.projects.credentials import Credentials
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.files_in_archive import EveryFile
from benethos_officina_server.domain.projects.folders_and_links import FoldersAndLinks
from benethos_officina_server.domain.projects.histories import Histories
from benethos_officina_server.domain.projects.listing import Lists
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.skills import SkillLists
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import Reader, UnknownRunError
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.system import System
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.pauses import Pauses
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.tree.wishes import Wishes
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.sessions import SessionLimits
from benethos_officina_server.web.actions import add_action_routes
from benethos_officina_server.web.answers import (
    agent_sent,
    event_sent,
    held_line_sent,
    run_sent,
    waiting_sent,
)
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.chats import add_chat_routes
from benethos_officina_server.web.clearing import add_clearing_routes
from benethos_officina_server.web.console import add_console_routes
from benethos_officina_server.web.credentials import add_credential_routes
from benethos_officina_server.web.download import add_download_routes
from benethos_officina_server.web.entries import add_entry_routes
from benethos_officina_server.web.factors import add_factor_routes
from benethos_officina_server.web.files import add_file_routes
from benethos_officina_server.web.folders_and_links import add_folder_and_link_routes
from benethos_officina_server.web.headers import OwnHeaders
from benethos_officina_server.web.lists import add_list_routes
from benethos_officina_server.web.live import After, add_live_routes
from benethos_officina_server.web.notes import add_note_routes
from benethos_officina_server.web.own_user import add_own_user_routes
from benethos_officina_server.web.points import add_point_routes
from benethos_officina_server.web.projects import add_archive_routes, add_project_routes
from benethos_officina_server.web.public_address import OwnNames
from benethos_officina_server.web.removed_files import add_removed_file_routes
from benethos_officina_server.web.session import add_session_routes
from benethos_officina_server.web.skills import add_skill_routes
from benethos_officina_server.web.system import add_system_routes
from benethos_officina_server.web.text_files import add_text_file_routes
from benethos_officina_server.web.threads import add_thread_routes
from benethos_officina_server.web.tokens import add_token_routes
from benethos_officina_server.web.users import add_user_routes
from benethos_officina_server.web.who_asks import SignIn, WhoAsks

_UNKNOWN_RUN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown run"}}

Limit = Annotated[int, Query(ge=1, le=1000)]
RunsInPage = Annotated[int | None, Query(ge=1, le=200)]
# How many runs come when the request does not say it.
_RUNS_IN_PAGE = 100
# The longest text of a request takes about a tenth of it. A route that takes a file
# has a limit of its own, and so has one that answers before the sign-in.
MOST_IN_A_REQUEST = 2_000_000


def create_app(
    reader: Reader,
    projects: Projects,
    credentials: Credentials,
    files: Files,
    removed_files: RemovedFiles,
    packs: RepositoryPacks,
    waiting_files: WaitingFiles,
    folders_and_links: FoldersAndLinks,
    threads: Threads,
    chats: Chats,
    results: Results,
    lists: Lists,
    runs: Runs,
    messages: Messages,
    verdicts: Verdicts,
    wishes: Wishes,
    pauses: Pauses,
    console: ConsoleByPerson,
    points: PointStories,
    written_memory: MemoryWrittenOut,
    histories: Histories,
    every_file: EveryFile,
    point_questions: PointQuestions,
    memory: MemoryByPerson,
    skills: SkillLists,
    system: System,
    live: Live,
    sign_in: SignIn,
    *,
    host: str = "127.0.0.1",
    public_address: str | None = None,
) -> FastAPI:
    """Build the application.

    ``host`` is the address it listens on, and ``public_address`` the one of its page
    when a proxy stands in front of it.
    """
    app = FastAPI(
        title="Officina server",
        version="0",
        openapi_url="/api/openapi.json",
        # These pages load scripts from another server.
        docs_url=None,
        redoc_url=None,
    )
    _add_layers(app, sign_in, host, public_address)

    @app.exception_handler(RequestValidationError)
    async def refuse(_: Request, error: Exception) -> JSONResponse:
        """Name the fields that are wrong. What was sent can be a secret."""
        problems = error.errors() if isinstance(error, RequestValidationError) else ()
        told = ("type", "loc", "msg")
        said = [{name: one[name] for name in told} for one in problems]
        return JSONResponse({"detail": said}, 422)

    _add_run_routes(app, reader)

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

    add_session_routes(app, sign_in)
    add_token_routes(app, sign_in.entrance.tokens)
    add_user_routes(app, sign_in.entrance)
    add_own_user_routes(app, sign_in.entrance)
    add_factor_routes(app, sign_in.entrance.factors)
    add_project_routes(app, projects)
    add_archive_routes(app, projects)
    add_credential_routes(app, credentials)
    add_file_routes(app, files)
    add_removed_file_routes(app, removed_files)
    add_download_routes(
        app, projects, files, packs, written_memory, histories, every_file
    )
    add_text_file_routes(app, waiting_files)
    add_folder_and_link_routes(app, folders_and_links)
    add_thread_routes(app, reader, threads, results)
    add_console_routes(app, reader, console)
    add_chat_routes(app, reader, chats)
    add_list_routes(app, lists)
    add_note_routes(app, points, memory)
    add_point_routes(app, points, threads, projects)
    add_entry_routes(app, points, point_questions, memory)
    add_clearing_routes(app, points, memory)
    add_skill_routes(app, skills)
    add_system_routes(app, system)
    add_action_routes(app, reader, runs, messages, verdicts, wishes, pauses)
    add_live_routes(app, reader, live)
    return app


def _add_run_routes(app: FastAPI, reader: Reader) -> None:
    """Add the requests that read runs, their agents and their events."""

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


def _add_layers(
    app: FastAPI, sign_in: SignIn, host: str, public_address: str | None
) -> None:
    """Add what stands in front of every route. The last one comes first."""
    # A stranger gets the answer of ``WhoAsks``, whatever was sent.
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MOST_IN_A_REQUEST)
    app.add_middleware(WhoAsks, sign_in=sign_in)
    app.add_middleware(OwnNames, host=host, public_address=public_address)
    app.add_middleware(OwnHeaders)


def describe() -> dict[str, Any]:
    """Return the OpenAPI description. It needs no database."""
    reader = cast(Reader, None)
    return create_app(
        reader,
        cast(Projects, None),
        cast(Credentials, None),
        cast(Files, None),
        cast(RemovedFiles, None),
        cast(RepositoryPacks, None),
        cast(WaitingFiles, None),
        cast(FoldersAndLinks, None),
        cast(Threads, None),
        cast(Chats, None),
        cast(Results, None),
        cast(Lists, None),
        cast(Runs, None),
        cast(Messages, None),
        cast(Verdicts, None),
        cast(Wishes, None),
        cast(Pauses, None),
        cast(ConsoleByPerson, None),
        cast(PointStories, None),
        cast(MemoryWrittenOut, None),
        cast(Histories, None),
        cast(EveryFile, None),
        cast(PointQuestions, None),
        cast(MemoryByPerson, None),
        cast(SkillLists, None),
        cast(System, None),
        Live(reader),
        SignIn(Entrance(cast(Any, None), SessionLimits(), None, cast(Any, None)), ""),
    ).openapi()
