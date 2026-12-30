"""The requests that are about the sign-in and the own user."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_client.connection import Connection, body_of
from benethos_officina_common.users import (
    MadeToken,
    NewToken,
    OwnSessionList,
    OwnUser,
    OwnUserChange,
    PasswordChange,
    Session,
    SignInPage,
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

    async def own_user(self) -> OwnUser:
        """Return the own user. A program with a token learns here whose it is."""
        return OwnUser.model_validate_json(await self._ask("GET", "/api/me"))

    async def write_own_text(self, text: str) -> OwnUser:
        """Change what the own agents are to be told."""
        body = body_of(OwnUserChange, text=text)
        return OwnUser.model_validate_json(await self._ask("PATCH", "/api/me", body))

    async def own_sessions(self) -> OwnSessionList:
        """Return where the own user is signed in."""
        answer = await self._ask("GET", "/api/me/sessions")
        return OwnSessionList.model_validate_json(answer)

    async def end_own_session(self, session_id: UUID) -> None:
        await self._ask("DELETE", f"/api/me/sessions/{session_id}")

    async def end_other_sessions(self) -> None:
        """End every session of the own user but the one of this client."""
        await self._ask("DELETE", "/api/me/sessions")

    async def own_sign_ins(
        self, most: int = 50, after: int | None = None
    ) -> SignInPage:
        """Return what happened to the own user, the newest first.

        ``after`` is the number of an entry. Those that are older than it follow.
        """
        query = {"most": most} if after is None else {"most": most, "after": after}
        answer = await self._ask("GET", "/api/me/sign-ins", **query)
        return SignInPage.model_validate_json(answer)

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
