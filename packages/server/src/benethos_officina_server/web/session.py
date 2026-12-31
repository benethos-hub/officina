"""The requests to sign in and out and to change the own password."""

from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from benethos_officina_common.users import (
    PasswordChange,
    Session,
    SignedInUser,
    SignInWithPassword,
)
from benethos_officina_server.domain.users.sessions import (
    NewSession,
    PasswordRefusedError,
    SignedIn,
    SignInRefusedError,
)
from benethos_officina_server.web.asking import (
    TOO_MANY,
    WITH_A_PROOF,
    Anybody,
    Somebody,
    given_with,
    refuse_what_does_not_hold,
)
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.who_asks import SignIn, address_of


def add_session_routes(app: FastAPI, sign_in: SignIn) -> None:
    """Add the requests of the sign-in."""
    sessions = sign_in.entrance.sessions

    def hand_over(response: Response, new: NewSession) -> None:
        response.set_cookie(
            sign_in.cookie, new.secret, path="/api", httponly=True, samesite="strict"
        )

    @app.get("/api/session")
    async def read_session(asks: Anybody) -> Session:
        """Say who is signed in. It answers when nobody is, too."""
        exist = asks is not None or await sessions.users_exist()
        return _sent(asks, users_exist=exist, required=sign_in.required)

    @app.post(
        "/api/session",
        dependencies=[Depends(refuse_other_sites)],
        responses=TOO_MANY
        | {403: {"description": "The name and the password do not hold together"}},
    )
    async def begin_session(
        given: SignInWithPassword, request: Request, response: Response
    ) -> Session:
        """Sign in. The answer sets a cookie that a script cannot read.

        A name that nobody has, a wrong password, a user who is switched off and a
        one-time password that does not hold any more get the same answer.
        """
        password = given.password.get_secret_value()
        try:
            with refuse_what_does_not_hold():
                new = await sessions.begin(
                    given.name, password, address_of(request), _browser(request)
                )
        except SignInRefusedError:
            raise HTTPException(403, "The name or the password is wrong.") from None
        await _end(request)
        hand_over(response, new)
        return _sent(new.signed_in, users_exist=True, required=sign_in.required)

    @app.delete(
        "/api/session", status_code=204, dependencies=[Depends(refuse_other_sites)]
    )
    async def end_session(request: Request, response: Response) -> None:
        """Sign out. It is no error when nobody is signed in."""
        await _end(request)
        response.delete_cookie(
            sign_in.cookie, path="/api", httponly=True, samesite="strict"
        )

    async def _end(request: Request) -> None:
        """End the session that the browser came with."""
        secret = request.cookies.get(sign_in.cookie)
        if secret:
            await sessions.end(secret)

    @app.put("/api/me/password", responses=WITH_A_PROOF)
    async def change_password(
        change: PasswordChange, request: Request, response: Response, asks: Somebody
    ) -> Session:
        """Take a new password. All other sessions of the user end.

        `proof` is left out after a sign-in with a one-time password.
        """
        given = given_with(request, change.proof)
        new_password = change.new_password.get_secret_value()
        try:
            with refuse_what_does_not_hold():
                new = await sessions.change_password(
                    asks, given, new_password, _browser(request)
                )
        except PasswordRefusedError as error:
            raise HTTPException(422, str(error)) from None
        hand_over(response, new)
        return _sent(new.signed_in, users_exist=True, required=sign_in.required)


def _browser(request: Request) -> str:
    return request.headers.get("user-agent", "")


def _sent(signed_in: SignedIn | None, *, users_exist: bool, required: bool) -> Session:
    if signed_in is None:
        return Session(
            state="nobody", user=None, users_exist=users_exist, required=required
        )
    user = signed_in.user
    return Session(
        state="password_due" if signed_in.password_due else "signed_in",
        user=SignedInUser(id=user.id, name=user.name, administrator=user.administrator),
        users_exist=users_exist,
        required=required,
    )
