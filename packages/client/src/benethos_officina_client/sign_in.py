"""The requests that are about the sign-in."""

from __future__ import annotations

from benethos_officina_client.connection import Connection, body_of
from benethos_officina_common.users import PasswordChange, Session, SignInWithPassword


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
