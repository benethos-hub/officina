"""The requests for the tokens of the own user."""

from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response

from benethos_officina_common import users as sent
from benethos_officina_server.domain.users.tokens import Tokens, UnknownTokenError
from benethos_officina_server.shared.users import Token
from benethos_officina_server.web.asking import (
    NOBODY,
    WITH_A_PROOF,
    Somebody,
    given_with,
    refuse_what_does_not_hold,
)

_PATH = "/api/me/tokens"


def add_token_routes(app: FastAPI, tokens: Tokens) -> None:
    @app.get(_PATH, responses=NOBODY)
    async def list_tokens(asks: Somebody) -> sent.TokenList:
        """List the tokens of the own user, the newest first, also those that ended."""
        found = await tokens.of_user(asks.user.id)
        return sent.TokenList(tokens=[_sent(one) for one in found])

    @app.post(_PATH, status_code=201, responses=WITH_A_PROOF)
    async def make_token(
        new: sent.NewToken, request: Request, response: Response, asks: Somebody
    ) -> sent.MadeToken:
        """Make a token for a program. No later answer holds its value."""
        with refuse_what_does_not_hold():
            given = given_with(request, new.proof)
            made = await tokens.make(asks.user, new.name, new.days, given)
        response.headers["Cache-Control"] = "no-store"
        return sent.MadeToken(token=_sent(made.token), value=made.value)

    @app.delete(
        _PATH + "/{token_id}",
        status_code=204,
        responses=NOBODY | {404: {"description": "Unknown token"}},
    )
    async def remove_token(token_id: UUID, asks: Somebody) -> None:
        """End a token at once."""
        try:
            await tokens.remove(asks.user.id, token_id)
        except UnknownTokenError:
            raise HTTPException(404, "There is no token with this id.") from None


def _sent(token: Token) -> sent.Token:
    return sent.Token(
        id=token.id, name=token.name, ends=token.ends_at, last_used=token.used_at
    )
