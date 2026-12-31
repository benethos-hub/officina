"""The requests to sign in and out and to change the own password."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from benethos_officina_common.users import (
    PasswordChange,
    SecondStep,
    Session,
    SignedInUser,
    SignInWithPassword,
)
from benethos_officina_server.domain.users.factors import NoPasskeyError
from benethos_officina_server.domain.users.second_step import StepOverError
from benethos_officina_server.domain.users.sessions import (
    PasswordRefusedError,
    SecondRefusedError,
    SignInRefusedError,
)
from benethos_officina_server.domain.users.signed_in import (
    FirstStep,
    NewSession,
    SignedIn,
)
from benethos_officina_server.web.asking import (
    NO_PASSKEY,
    TOO_MANY,
    WITH_A_PROOF,
    Anybody,
    Somebody,
    given_with,
    place_of,
    refuse_what_does_not_hold,
    second_in,
)
from benethos_officina_server.web.origin import over_tls, refuse_other_sites
from benethos_officina_server.web.who_asks import SignIn, address_of

# A sign-in takes a name and a password, or the answer of a passkey. Anybody can
# send it.
MOST_IN_A_SIGN_IN = 64_000


def add_session_routes(app: FastAPI, sign_in: SignIn) -> None:
    """Add the requests of the sign-in."""
    sessions = sign_in.entrance.sessions
    _add_steps(app, sign_in)

    @app.get("/api/session")
    async def read_session(request: Request, asks: Anybody) -> Session:
        """Say who is signed in. It answers when nobody is, too."""
        found: SignedIn | FirstStep | None = asks
        secret = sign_in.secret_in(request)
        if found is None and secret:
            found = await sessions.waiting(secret, place_of(request))
        exist = found is not None or await sessions.users_exist()
        return _sent(found, users_exist=exist)

    @app.delete(
        "/api/session", status_code=204, dependencies=[Depends(refuse_other_sites)]
    )
    async def end_session(request: Request, response: Response) -> None:
        """Sign out. It is no error when nobody is signed in."""
        await _end(sign_in, request)
        response.delete_cookie(
            sign_in.cookie_for(request),
            path=_path(request),
            secure=over_tls(request),
            httponly=True,
            samesite="strict",
        )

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
        _hand_over(sign_in, request, response, new)
        return _sent(new.signed_in, users_exist=True)


def _add_steps(app: FastAPI, sign_in: SignIn) -> None:
    """Add the two steps of a sign-in."""
    sessions = sign_in.entrance.sessions

    @app.post(
        "/api/session",
        max_body_size=MOST_IN_A_SIGN_IN,
        dependencies=[Depends(refuse_other_sites)],
        responses=TOO_MANY
        | {403: {"description": "The name and the password do not hold together"}},
    )
    async def begin_session(
        given: SignInWithPassword, request: Request, response: Response
    ) -> Session:
        """Sign in. The answer sets a cookie that a script cannot read.

        With `second_factor_due` the user shows the second factor next.

        A name that nobody has, a wrong password, a user who is switched off and a
        one-time password that does not hold any more get the same answer.
        """
        password = given.password.get_secret_value()
        try:
            with refuse_what_does_not_hold():
                new = await sessions.begin(
                    given.name,
                    password,
                    address_of(request),
                    _browser(request),
                    place_of(request),
                )
        except SignInRefusedError:
            raise HTTPException(403, "The name or the password is wrong.") from None
        await _end(sign_in, request)
        _hand_over(sign_in, request, response, new)
        found = new if isinstance(new, FirstStep) else new.signed_in
        return _sent(found, users_exist=True)

    @app.post(
        "/api/session/second-factor",
        max_body_size=MOST_IN_A_SIGN_IN,
        dependencies=[Depends(refuse_other_sites)],
        responses=TOO_MANY
        | {
            401: {"description": "No sign-in waits for a second factor any more"},
            403: {"description": "The second factor is wrong"},
        },
    )
    async def show_second_factor(
        given: SecondStep, request: Request, response: Response
    ) -> Session:
        """Take the second step of a sign-in, with one of the ways that it named.

        The sign-in ends after five minutes or five wrong tries. With 429 another way
        can still be open, since codes of an app alone make the user wait.
        """
        secret = sign_in.secret_in(request) or ""
        try:
            with refuse_what_does_not_hold():
                new = await sessions.take_second_step(
                    secret,
                    second_in(request, given),
                    address_of(request),
                    _browser(request),
                )
        except StepOverError:
            raise HTTPException(401, "The sign-in is over. Begin again.") from None
        except SecondRefusedError:
            raise HTTPException(403, "The second factor is wrong.") from None
        _hand_over(sign_in, request, response, new)
        return _sent(new.signed_in, users_exist=True)

    @app.post(
        "/api/session/second-factor/passkey",
        max_body_size=MOST_IN_A_SIGN_IN,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            401: {"description": "No sign-in waits for a second factor any more"},
            409: {"description": "The user has no passkey for this address"},
        },
    )
    async def ask_device(request: Request) -> dict[str, Any]:
        """Return what the browser asks a device for the second step.

        The answer counts once and within five minutes. A new question takes the place
        of the one before.
        """
        secret = sign_in.secret_in(request) or ""
        try:
            return await sessions.ask_device(secret, place_of(request))
        except StepOverError:
            raise HTTPException(401, "The sign-in is over. Begin again.") from None
        except NoPasskeyError:
            raise HTTPException(409, NO_PASSKEY) from None


def _hand_over(
    sign_in: SignIn,
    request: Request,
    response: Response,
    new: NewSession | FirstStep,
) -> None:
    response.set_cookie(
        sign_in.cookie_for(request),
        new.secret,
        path=_path(request),
        secure=over_tls(request),
        httponly=True,
        samesite="strict",
    )


def _path(request: Request) -> str:
    """Return the paths that the cookie is for. Its name over HTTPS asks for all."""
    return "/" if over_tls(request) else "/api"


async def _end(sign_in: SignIn, request: Request) -> None:
    """End the session that the browser came with."""
    secret = sign_in.secret_in(request)
    if secret:
        await sign_in.entrance.sessions.end(secret)


def _browser(request: Request) -> str:
    return request.headers.get("user-agent", "")


def _sent(found: SignedIn | FirstStep | None, *, users_exist: bool) -> Session:
    if found is None:
        return Session(
            state="nobody",
            ways=[],
            user=None,
            users_exist=users_exist,
        )
    user = found.user
    if isinstance(found, FirstStep):
        state, ways = "second_factor_due", list(found.ways)
    else:
        state, ways = "password_due" if found.password_due else "signed_in", []
    return Session(
        state=state,
        ways=ways,
        user=SignedInUser(id=user.id, name=user.name, administrator=user.administrator),
        users_exist=users_exist,
    )
