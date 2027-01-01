"""The requests of an administrator about the users, and the record."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request

from benethos_officina_common import users as sent
from benethos_officina_common.texts import MAX_NUMBER
from benethos_officina_server.domain.chats.leaving import ProjectsLeftError
from benethos_officina_server.domain.users.accounts import (
    Account,
    Accounts,
    UnknownUserError,
)
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.record import RecordPage
from benethos_officina_server.domain.users.signed_in import SignedIn
from benethos_officina_server.domain.users.users import UserRefusedError, Users
from benethos_officina_server.shared.users import Named
from benethos_officina_server.web.asking import (
    NOBODY,
    TOO_MANY,
    Managing,
    ReadingAll,
    Somebody,
    given_with,
    refuse_what_does_not_hold,
)

_PATH = "/api/users"
_ONE = _PATH + "/{user_id}"
_NOT_ALLOWED: dict[int | str, dict[str, Any]] = NOBODY | {
    403: {"description": "Only an administrator does this, or the proof does not hold"}
}
_TAKEN: dict[int | str, dict[str, Any]] = {
    409: {"description": "The name is taken, or it is the own user"}
}
_UNKNOWN: dict[int | str, dict[str, Any]] = {404: {"description": "Unknown user"}}
_ABOUT_ONE = _NOT_ALLOWED | _TAKEN | _UNKNOWN


# The number of an entry that a reader of the record has.
AfterEntry = Annotated[int | None, Query(ge=1, le=MAX_NUMBER)]


def add_active_user_routes(app: FastAPI, users: Users) -> None:
    @app.get(f"{_PATH}/active", responses=NOBODY)
    async def list_active_users(asks: Somebody) -> sent.ActiveUserList:
        """List the names of the active users, for whoever chooses one of them."""
        found = await users.active()
        return sent.ActiveUserList(
            users=[sent.ActiveUser(id=one.id, name=one.name) for one in found]
        )


def add_user_routes(app: FastAPI, entrance: Entrance) -> None:
    accounts = entrance.accounts

    @app.get(_PATH, responses=_NOT_ALLOWED)
    async def list_users(asks: Managing) -> sent.AccountList:
        """List every user, in the order of their names."""
        return sent.AccountList(users=[_sent(one) for one in await accounts.all()])

    @app.post(_PATH, status_code=201, responses=_NOT_ALLOWED | _TAKEN | TOO_MANY)
    async def make_user(
        new: sent.NewUser, request: Request, asks: Managing
    ) -> sent.MadeUser:
        """Make a user with a one-time password. No later answer holds it."""
        with _refuse():
            account, made = await accounts.make(
                asks.user,
                given_with(request, new.proof),
                new.name,
                new.role,
            )
        return sent.MadeUser(
            user=_sent(account), password=made.password, until=made.holds_until
        )

    @app.patch(_ONE, responses=_ABOUT_ONE | TOO_MANY)
    async def change_user(
        user_id: UUID, change: sent.UserChange, request: Request, asks: Managing
    ) -> sent.Account:
        """Change one thing of a user.

        Every change but switching off needs `proof`. A user who is switched off loses
        the sessions and the tokens, and what works or waits in the chats of the user is
        stopped. The own user takes another name alone.
        """
        with _refuse():
            return _sent(await _change(accounts, asks, request, user_id, change))

    @app.post(_ONE + "/password", responses=_ABOUT_ONE | TOO_MANY)
    async def give_one_time_password(
        user_id: UUID,
        proof: sent.ProofOfAsker,
        request: Request,
        asks: Managing,
    ) -> sent.OneTimePassword:
        """Give another user a one-time password. Their sessions and tokens end.

        No later answer holds it. A user who is switched off gets none.
        """
        with _refuse():
            made = await accounts.give_one_time_password(
                asks.user, given_with(request, proof.proof), user_id
            )
        return sent.OneTimePassword(password=made.password, until=made.holds_until)

    @app.delete(_ONE, status_code=204, responses=_ABOUT_ONE | TOO_MANY)
    async def remove_user(
        user_id: UUID, removal: sent.UserRemoval, request: Request, asks: Managing
    ) -> None:
        """Remove another user. What they did stays. Nothing brings the user back.

        `next_owner` gets every project that the user owns. The request is refused when
        there are any and it names no active user.
        """
        with _refuse():
            given = given_with(request, removal.proof)
            await accounts.remove(asks.user, given, user_id, removal.next_owner)

    @app.delete(_ONE + "/sessions", status_code=204, responses=_ABOUT_ONE)
    async def end_sessions(user_id: UUID, request: Request, asks: Managing) -> None:
        """End every session of another user."""
        with _refuse():
            await accounts.end_sessions(asks.user, given_with(request, None), user_id)

    @app.delete(_ONE + "/tokens", status_code=204, responses=_ABOUT_ONE)
    async def end_tokens(user_id: UUID, request: Request, asks: Managing) -> None:
        """End every token of another user."""
        with _refuse():
            await accounts.end_tokens(asks.user, given_with(request, None), user_id)

    @app.delete(
        _ONE + "/second-factor", status_code=204, responses=_ABOUT_ONE | TOO_MANY
    )
    async def take_second_factor(
        user_id: UUID, proof: sent.ProofOfAsker, request: Request, asks: Managing
    ) -> None:
        """Take every second factor of another user away. Their sessions and tokens end.

        Their password lets them in alone then.
        """
        with _refuse():
            given = given_with(request, proof.proof)
            await accounts.take_factors(asks.user, given, user_id)

    @app.get("/api/sign-ins", responses=_NOT_ALLOWED)
    async def read_sign_ins(
        asks: ReadingAll,
        most: sent.EntriesInPage = 50,
        after: AfterEntry = None,
        user: Annotated[UUID | None, Query()] = None,
    ) -> sent.SignInPage:
        """Read what happened to the users, the newest first.

        `after` is the number of an entry. Those that are older than it follow.
        `user` is the id of a user. An entry is kept for 90 days.
        """
        return record_sent(await entrance.record.page(most, after, user))


async def _change(
    accounts: Accounts,
    asks: SignedIn,
    request: Request,
    user_id: UUID,
    change: sent.UserChange,
) -> Account:
    given = given_with(request, change.proof)
    if change.name is not None:
        return await accounts.rename(asks.user, given, user_id, change.name)
    if change.role is not None:
        return await accounts.give_role(asks.user, given, user_id, change.role)
    off = bool(change.switched_off)
    return await accounts.switch(asks.user, given, user_id, off=off)


@contextmanager
def _refuse() -> Iterator[None]:
    try:
        with refuse_what_does_not_hold():
            yield
    except UnknownUserError:
        raise HTTPException(404, "There is no user with this id.") from None
    except (UserRefusedError, ProjectsLeftError) as error:
        raise HTTPException(409, str(error)) from None


def _sent(account: Account) -> sent.Account:
    user = account.user
    state = "active" if user.one_time_until is None else "password_due"
    return sent.Account(
        id=user.id,
        name=user.name,
        role=user.role,
        state=state if user.active else "switched_off",
        one_time_until=user.one_time_until,
        password_set_at=user.password_set_at,
        last_sign_in=user.last_sign_in_at,
        sessions=account.sessions,
        tokens=list(account.tokens),
        second_factors=list(account.factors),
        projects=account.projects,
    )


def record_sent(page: RecordPage) -> sent.SignInPage:
    """Return a page of the record as the API sends it."""
    entries = [
        sent.SignInEntry(
            number=one.number,
            time=one.time,
            kind=one.kind,
            user=_named(one.user),
            by=_named(one.by),
            address=one.address,
            about=one.about,
        )
        for one in page.entries
    ]
    return sent.SignInPage(entries=entries, older=page.older, total=page.total)


def _named(user: Named | None) -> sent.NamedUser | None:
    return None if user is None else sent.NamedUser(id=user.id, name=user.name)
