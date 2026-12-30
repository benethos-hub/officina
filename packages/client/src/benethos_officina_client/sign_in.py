"""The requests that are about the sign-in."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_client.connection import Connection, body_of
from benethos_officina_common.users import (
    MadeToken,
    NewToken,
    PasswordChange,
    Session,
    SignInWithPassword,
    TokenList,
)


class SignInRequests(Connection):
    """Signs in and out. The client keeps the session until it is closed."""

    async def session(self) -> Session:
        """Return who is signed in, also when nobody is."""
        return Session.model_validate_json(await self._ask("GET", "/api/session"))

    async def sign_in(self, name: str, password: str) -> Session:
        """Sign in. With a one-time password a new one has to be chosen next."""
        body = body_of(SignInWithPassword, name=name, password=password)
        answer = await self._ask("POST", "/api/session", body)
        return Session.model_validate_json(answer)

    async def sign_out(self) -> None:
        await self._ask("DELETE", "/api/session")

    async def change_password(self, new: str, until_now: str | None = None) -> Session:
        """Choose a new password. All other sessions of the user end.

        ``until_now`` is not needed after a sign-in with a one-time password.
        """
        proof = {} if until_now is None else {"proof": {"password": until_now}}
        body = body_of(PasswordChange, new_password=new, **proof)
        answer = await self._ask("PUT", "/api/me/password", body)
        return Session.model_validate_json(answer)

    async def tokens(self) -> TokenList:
        """Return the tokens of the own user, also those that ended."""
        return TokenList.model_validate_json(await self._ask("GET", "/api/me/tokens"))

    async def make_token(self, name: str, days: int, password: str) -> MadeToken:
        """Make a token for a program. No later answer holds its value."""
        body = body_of(NewToken, name=name, days=days, proof={"password": password})
        answer = await self._ask("POST", "/api/me/tokens", body)
        return MadeToken.model_validate_json(answer)

    async def remove_token(self, token_id: UUID) -> None:
        """End a token at once."""
        await self._ask("DELETE", f"/api/me/tokens/{token_id}")
