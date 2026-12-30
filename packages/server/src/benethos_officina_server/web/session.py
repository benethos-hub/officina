"""The requests to sign in and out and to change the own password."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any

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
    TooManyTriesError,
)
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.who_asks import SignIn

_TOO_MANY: dict[int | str, dict[str, Any]] = {
    429: {"description": "Too many wrong tries. `Retry-After` holds the seconds."}
}


def _signed_in(request: Request) -> SignedIn | None:
    found: SignedIn | None = request.state.signed_in
    return found


Asks = Annotated[SignedIn | None, Depends(_signed_in)]


def add_session_routes(app: FastAPI, sign_in: SignIn) -> None:
    """Add the requests of the sign-in."""
    sessions = sign_in.sessions

    def hand_over(response: Response, new: NewSession) -> None:
        response.set_cookie(
            sign_in.cookie, new.secret, path="/api", httponly=True, samesite="strict"
        )

    @app.get("/api/session")
    async def read_session(asks: Asks) -> Session:
        """Say who is signed in. It answers when nobody is, too."""
        exist = asks is not None or await sessions.users_exist()
        return _sent(asks, users_exist=exist, required=sign_in.required)

    @app.post(
        "/api/session",
        dependencies=[Depends(refuse_other_sites)],
        responses=_TOO_MANY
        | {403: {"description": "The name and the password do not hold together"}},
    )
    async def begin_session(
        given: SignInWithPassword, request: Request, response: Response
    ) -> Session:
        """Sign in. The answer sets a cookie that a script cannot read.

        A name that nobody has, a wrong password, a user who is switched off and a
        one-time password that does not hold any more get the same answer.
        """
        with _refuse("The name or the password is wrong."):
            new = await sessions.begin(
                given.name,
                given.password.get_secret_value(),
                _address(request),
                _browser(request),
            )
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

    @app.put(
        "/api/me/password",
        responses=_TOO_MANY
        | {
            401: {"description": "Nobody is signed in"},
            403: {"description": "The proof does not hold"},
        },
    )
    async def change_password(
        change: PasswordChange, request: Request, response: Response, asks: Asks
    ) -> Session:
        """Take a new password. All other sessions of the user end.

        `proof` is left out after a sign-in with a one-time password.
        """
        if asks is None:
            raise HTTPException(401, "Nobody is signed in.")
        old = None if change.proof is None else change.proof.password.get_secret_value()
        with _refuse("The password until now is wrong."):
            new = await sessions.change_password(
                asks,
                old,
                change.new_password.get_secret_value(),
                _address(request),
                _browser(request),
            )
        hand_over(response, new)
        return _sent(new.signed_in, users_exist=True, required=sign_in.required)


@contextmanager
def _refuse(wrong: str) -> Iterator[None]:
    """Answer what went wrong with a password. ``wrong`` is said of a wrong one."""
    try:
        yield
    except SignInRefusedError:
        raise HTTPException(403, wrong) from None
    except PasswordRefusedError as error:
        raise HTTPException(422, str(error)) from None
    except TooManyTriesError as error:
        after = {"Retry-After": str(error.seconds)}
        raise HTTPException(429, str(error), after) from None


def _address(request: Request) -> str:
    return "unknown" if request.client is None else request.client.host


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
