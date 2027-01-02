"""The application that answers the web interface."""

from __future__ import annotations

from dataclasses import fields
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.body_limit import RequestBodyLimitMiddleware

from benethos_officina_server.domain.rights import NotAllowedError
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.sessions import SessionLimits
from benethos_officina_server.web.actions import add_action_routes
from benethos_officina_server.web.chats import add_chat_routes
from benethos_officina_server.web.clearing import add_clearing_routes
from benethos_officina_server.web.console import add_console_routes
from benethos_officina_server.web.credentials import add_credential_routes
from benethos_officina_server.web.download import add_download_routes
from benethos_officina_server.web.entries import add_entry_routes
from benethos_officina_server.web.factors import add_factor_routes
from benethos_officina_server.web.files import add_file_routes
from benethos_officina_server.web.headers import OwnHeaders
from benethos_officina_server.web.links import add_link_routes
from benethos_officina_server.web.lists import add_list_routes
from benethos_officina_server.web.live import add_live_routes
from benethos_officina_server.web.members import add_member_routes
from benethos_officina_server.web.notes import add_note_routes
from benethos_officina_server.web.own_user import add_own_user_routes
from benethos_officina_server.web.owners import add_owner_routes
from benethos_officina_server.web.pages import BuiltPages, Pages
from benethos_officina_server.web.parts import PartsOfWeb
from benethos_officina_server.web.points import add_point_routes
from benethos_officina_server.web.projects import add_archive_routes, add_project_routes
from benethos_officina_server.web.public_address import OwnNames
from benethos_officina_server.web.refusals import NO_MORE, wrong_fields
from benethos_officina_server.web.removed_files import add_removed_file_routes
from benethos_officina_server.web.runs import add_run_routes
from benethos_officina_server.web.session import add_session_routes
from benethos_officina_server.web.skills import add_skill_routes
from benethos_officina_server.web.system import add_system_routes
from benethos_officina_server.web.text_files import add_text_file_routes
from benethos_officina_server.web.threads import add_thread_routes
from benethos_officina_server.web.tokens import add_token_routes
from benethos_officina_server.web.users import add_active_user_routes, add_user_routes
from benethos_officina_server.web.waiting import add_waiting_routes
from benethos_officina_server.web.who_asks import SignIn, WhoAsks
from benethos_officina_server.web.who_may import WhoMay

# The longest text of a request takes about a tenth of it. A route that takes a file
# has a limit of its own, and so has one that answers before the sign-in.
MOST_IN_A_REQUEST = 2_000_000


def create_app(
    parts: PartsOfWeb,
    *,
    host: str = "127.0.0.1",
    public_address: str | None = None,
    pages: Pages | None = None,
) -> FastAPI:
    """Build the application.

    ``host`` is the address it listens on, and ``public_address`` the one of its page
    when a proxy stands in front of it. ``pages`` are the files of the web interface.
    Without them it answers the API alone.
    """
    app = FastAPI(
        title="Officina server",
        version="0",
        openapi_url="/api/openapi.json",
        # These pages load scripts from another server.
        docs_url=None,
        redoc_url=None,
    )
    _add_layers(app, parts, host, public_address, pages)

    @app.exception_handler(RequestValidationError)
    async def refuse(_: Request, error: Exception) -> JSONResponse:
        problems = error.errors() if isinstance(error, RequestValidationError) else ()
        return JSONResponse({"detail": wrong_fields(problems)}, 422)

    @app.exception_handler(NotAllowedError)
    async def refuse_late(_: Request, _error: Exception) -> JSONResponse:
        # ``WhoMay`` let it through, and the access was lowered since.
        return JSONResponse({"detail": NO_MORE}, 403)

    add_run_routes(app, parts.reader)
    add_waiting_routes(app, parts.reader)
    add_session_routes(app, parts.sign_in)
    add_token_routes(app, parts.sign_in.entrance.tokens)
    add_user_routes(app, parts.sign_in.entrance)
    add_active_user_routes(app, parts.sign_in.entrance.users)
    add_own_user_routes(app, parts.sign_in.entrance)
    add_factor_routes(app, parts.sign_in.entrance.factors)
    add_project_routes(app, parts.projects)
    add_archive_routes(app, parts.projects)
    add_owner_routes(app, parts.owners)
    add_credential_routes(app, parts.credentials)
    add_file_routes(app, parts.files)
    add_removed_file_routes(app, parts.removed_files)
    add_download_routes(
        app,
        parts.projects,
        parts.files,
        parts.packs,
        parts.written_memory,
        parts.histories,
        parts.every_file,
    )
    add_text_file_routes(app, parts.waiting_files)
    add_link_routes(app, parts.links)
    add_thread_routes(app, parts.reader, parts.threads, parts.results)
    add_console_routes(app, parts.reader, parts.console)
    add_chat_routes(app, parts.reader, parts.chats)
    add_member_routes(app, parts.project_members, parts.chat_members)
    add_list_routes(app, parts.lists)
    add_note_routes(app, parts.points, parts.memory)
    add_point_routes(app, parts.points, parts.threads, parts.projects)
    add_entry_routes(app, parts.points, parts.point_questions, parts.memory)
    add_clearing_routes(app, parts.points, parts.memory)
    add_skill_routes(app, parts.skills)
    add_system_routes(app, parts.system)
    add_action_routes(
        app,
        parts.reader,
        parts.runs,
        parts.messages,
        parts.verdicts,
        parts.wishes,
        parts.pauses,
    )
    add_live_routes(app, parts.reader, parts.live)
    return app


def _add_layers(
    app: FastAPI,
    parts: PartsOfWeb,
    host: str,
    public_address: str | None,
    pages: Pages | None,
) -> None:
    """Add what stands in front of every route. The last one comes first."""
    # A stranger gets the answer of ``WhoAsks`` or ``WhoMay``, whatever was sent.
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MOST_IN_A_REQUEST)
    app.add_middleware(WhoMay, router=app.router, places=parts.places)
    app.add_middleware(WhoAsks, sign_in=parts.sign_in)
    if pages is not None:
        app.add_middleware(BuiltPages, pages=pages)
    app.add_middleware(OwnNames, host=host, public_address=public_address)
    app.add_middleware(OwnHeaders)


def describe() -> dict[str, Any]:
    """Return the OpenAPI description. It needs no database."""
    return without_parts().openapi()


def without_parts() -> FastAPI:
    """Build the application with its paths alone. It answers no request."""
    parts: dict[str, Any] = {one.name: None for one in fields(PartsOfWeb)}
    nobody = Entrance(cast(Any, None), SessionLimits(), None, cast(Any, None))
    parts |= {"live": Live(cast(Any, None)), "sign_in": SignIn(nobody, "")}
    return create_app(PartsOfWeb(**parts))
