"""Several users of a test, each with a browser."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from httpx import AsyncClient, Response

from given_browsers import another_browser


class Person:
    """A user with a browser."""

    def __init__(self, browser: AsyncClient, user: dict[str, str]) -> None:
        self.browser, self.user = browser, user
        self.id = UUID(user["id"])

    async def ask(self, act: str, body: Any = None, **ids: Any) -> Response:
        """Send a request, such as ``GET /api/chats/{chat_id}``."""
        method, path = act.split()
        return await self.browser.request(method, path.format(**ids), json=body)

    async def read(self, path: str, **query: Any) -> Any:
        answer = await self.browser.get(path, params=query)
        assert answer.is_success, (path, answer.text)
        return answer.json()

    async def begin(self, text: str) -> UUID:
        """Begin a chat and return its id."""
        begun = await self.ask("POST /api/chats", {"text": text})
        assert begun.status_code == 201, begun.text
        return UUID(begun.json()["id"])

    async def share(self, chat_id: UUID, to: Person, access: str) -> Response:
        act = "PUT /api/chats/{chat_id}/members/{user_id}"
        return await self.ask(act, {"access": access}, chat_id=chat_id, user_id=to.id)


@asynccontextmanager
async def people_at(
    api: AsyncClient, url: str, let_in: Callable[..., Any], *names: str
) -> AsyncIterator[list[Person]]:
    """Let users in who never signed in. Ada is an administrator, the others are not.

    ``url`` is that of the database, and ``let_in`` the fixture of that name.
    """
    people = []
    for name in names:
        role = "administrator" if name == "Ada" else "user"
        signed_in = let_in(url, name=name, role=role)
        people.append(Person(another_browser(api), signed_in.user))
        people[-1].browser.headers.update(signed_in.headers)
    yield people
    for one in people:
        await one.browser.aclose()
