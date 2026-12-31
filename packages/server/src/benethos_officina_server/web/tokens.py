"""The requests for the tokens of the own user."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response

from benethos_officina_common import users as sent
from benethos_officina_server.domain.users.tokens import (
    Tokens,
    TooManyTokensError,
    UnknownTokenError,
)
from benethos_officina_server.shared.users import Token
from benethos_officina_server.web.asking import (
    NOBODY,
    WITH_A_PROOF,
    Somebody,
    given_with,
    refuse_what_does_not_hold,
)
from benethos_officina_server.web.who_asks import address_of

_PATH = "/api/me/tokens"


def add_token_routes(app: FastAPI, tokens: Tokens) -> None:
    @app.get(_PATH, responses=NOBODY)
    async def list_tokens(asks: Somebody) -> sent.TokenList:
        """List the tokens of the own user, the newest first.

        One that ended is listed for 30 days more.
        """
        found = await tokens.of_user(asks.user.id)
        return sent.TokenList(tokens=[_sent(one) for one in found])

    @app.post(
        _PATH,
        status_code=201,
        responses=WITH_A_PROOF | {409: {"description": "The user has too many tokens"}},
    )
    async def make_token(
        new: sent.NewToken, request: Request, response: Response, asks: Somebody
    ) -> sent.MadeToken:
        """Make a token for a program. No later answer holds its value."""
        given = given_with(request, new.proof)
        try:
            with refuse_what_does_not_hold():
                made = await tokens.make(asks.user, new.name, new.days, given)
        except TooManyTokensError as error:
            raise HTTPException(409, str(error)) from None
        response.headers["Cache-Control"] = "no-store"
        return sent.MadeToken(token=_sent(made.token), value=made.value)

    @app.delete(
        _PATH + "/{token_id}",
        status_code=204,
        responses=NOBODY | {404: {"description": "Unknown token"}},
    )
    async def remove_token(token_id: UUID, request: Request, asks: Somebody) -> None:
        """End a token at once."""
        try:
            await tokens.remove(asks.user.id, token_id, address_of(request))
        except UnknownTokenError:
            raise HTTPException(404, "There is no token with this id.") from None


def _sent(token: Token) -> sent.Token:
    return sent.Token(
        id=token.id, name=token.name, ends=token.ends_at, last_used=token.used_at
    )
