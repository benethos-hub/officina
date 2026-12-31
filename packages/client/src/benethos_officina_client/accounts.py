"""The requests of an administrator about the users."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_client.connection import Connection, body_of
from benethos_officina_common.users import (
    Account,
    AccountList,
    MadeUser,
    NewUser,
    OneTimePassword,
    Proof,
    ProofOfAsker,
    SignInPage,
    UserChange,
)


class AccountRequests(Connection):
    """Manages the users. It needs the session of an administrator.

    ``proof`` is that of the administrator who asks: the password, and a second factor
    when there is one.
    """

    async def users(self) -> AccountList:
        """Return every user, in the order of their names."""
        return AccountList.model_validate_json(await self._ask("GET", "/api/users"))

    async def make_user(
        self, name: str, proof: Proof, *, administrator: bool = False
    ) -> MadeUser:
        """Make a user with a one-time password. No later answer holds it."""
        body = body_of(NewUser, name=name, administrator=administrator, proof=proof)
        answer = await self._ask("POST", "/api/users", body)
        return MadeUser.model_validate_json(answer)

    async def rename_user(self, user_id: UUID, name: str, proof: Proof) -> Account:
        return await self._change(user_id, body_of(UserChange, name=name, proof=proof))

    async def mark_administrator(
        self, user_id: UUID, proof: Proof, *, administrator: bool
    ) -> Account:
        """Give another user the mark of an administrator, or take it."""
        body = body_of(UserChange, administrator=administrator, proof=proof)
        return await self._change(user_id, body)

    async def switch_user_off(self, user_id: UUID) -> Account:
        """Switch another user off. The sessions and the tokens end."""
        return await self._change(user_id, body_of(UserChange, switched_off=True))

    async def switch_user_on(self, user_id: UUID, proof: Proof) -> Account:
        """Let another user sign in again."""
        body = body_of(UserChange, switched_off=False, proof=proof)
        return await self._change(user_id, body)

    async def _change(self, user_id: UUID, body: bytes) -> Account:
        answer = await self._ask("PATCH", f"/api/users/{user_id}", body)
        return Account.model_validate_json(answer)

    async def give_one_time_password(
        self, user_id: UUID, proof: Proof
    ) -> OneTimePassword:
        """Give another user a one-time password. No later answer holds it."""
        body = body_of(ProofOfAsker, proof=proof)
        answer = await self._ask("POST", f"/api/users/{user_id}/password", body)
        return OneTimePassword.model_validate_json(answer)

    async def end_sessions_of(self, user_id: UUID) -> None:
        """End every session of another user."""
        await self._ask("DELETE", f"/api/users/{user_id}/sessions")

    async def end_tokens_of(self, user_id: UUID) -> None:
        """End every token of another user."""
        await self._ask("DELETE", f"/api/users/{user_id}/tokens")

    async def take_second_factor_of(self, user_id: UUID, proof: Proof) -> None:
        """Take every second factor of another user away. Their sessions end."""
        body = body_of(ProofOfAsker, proof=proof)
        await self._ask("DELETE", f"/api/users/{user_id}/second-factor", body)

    async def remove_user(self, user_id: UUID, proof: Proof) -> None:
        """Remove another user. What they did stays. Nothing brings the user back."""
        body = body_of(ProofOfAsker, proof=proof)
        await self._ask("DELETE", f"/api/users/{user_id}", body)

    async def sign_ins(
        self, most: int = 50, after: int | None = None, user_id: UUID | None = None
    ) -> SignInPage:
        """Return what happened to the users, the newest first.

        ``after`` is the number of an entry. Those that are older than it follow.
        """
        query: dict[str, str | int] = {"most": most}
        if after is not None:
            query["after"] = after
        if user_id is not None:
            query["user"] = str(user_id)
        answer = await self._ask("GET", "/api/sign-ins", **query)
        return SignInPage.model_validate_json(answer)
