"""The requests for what belongs to the own user."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI, HTTPException, Request

from benethos_officina_common import users as sent
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.sessions import UnknownSessionError
from benethos_officina_server.shared.users import User
from benethos_officina_server.web.asking import NOBODY, Somebody
from benethos_officina_server.web.users import AfterEntry, record_sent
from benethos_officina_server.web.who_asks import address_of

_PATH = "/api/me"


def add_own_user_routes(app: FastAPI, entrance: Entrance) -> None:
    users, sessions = entrance.users, entrance.sessions

    @app.get(_PATH, responses=NOBODY)
    async def read_own_user(asks: Somebody) -> sent.OwnUser:
        """Read the own user. A program with a token learns here whose it is."""
        return _sent(asks.user, await users.text_of(asks.user.id))

    @app.patch(_PATH, responses=NOBODY)
    async def change_own_user(
        change: sent.OwnUserChange, asks: Somebody
    ) -> sent.OwnUser:
        """Change the text for the own agents."""
        await users.write_text(asks.user.id, change.text)
        return _sent(asks.user, change.text)

    @app.get(_PATH + "/sessions", responses=NOBODY)
    async def list_own_sessions(asks: Somebody) -> sent.OwnSessionList:
        """List where the own user is signed in, the one that was used last first."""
        found = await sessions.of_user(asks.user.id)
        return sent.OwnSessionList(
            sessions=[
                sent.OwnSession(
                    id=one.id,
                    browser=one.browser,
                    began=one.begun_at,
                    last_used=one.used_at,
                    own=one.id == asks.session_id,
                )
                for one in found
            ]
        )

    @app.delete(_PATH + "/sessions", status_code=204, responses=NOBODY)
    async def end_other_sessions(request: Request, asks: Somebody) -> None:
        """End every session of the own user but this one."""
        await sessions.end_others(asks, address_of(request))

    @app.delete(
        _PATH + "/sessions/{session_id}",
        status_code=204,
        responses=NOBODY | {404: {"description": "Unknown session"}},
    )
    async def end_own_session(
        session_id: UUID, request: Request, asks: Somebody
    ) -> None:
        """End a session of the own user."""
        try:
            await sessions.end_one(asks.user.id, session_id, address_of(request))
        except UnknownSessionError:
            raise HTTPException(404, "There is no session with this id.") from None

    @app.get(_PATH + "/sign-ins", responses=NOBODY)
    async def read_own_sign_ins(
        asks: Somebody,
        most: sent.EntriesInPage = 50,
        after: AfterEntry = None,
    ) -> sent.SignInPage:
        """Read what happened to the own user, the newest first.

        `after` is the number of an entry. Those that are older than it follow.
        """
        return record_sent(await entrance.record.page(most, after, asks.user.id))


def _sent(user: User, text: str) -> sent.OwnUser:
    return sent.OwnUser(
        id=user.id,
        name=user.name,
        administrator=user.role == sent.Role.ADMINISTRATOR,
        text=text,
        password_set_at=user.password_set_at,
    )
