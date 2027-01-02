"""What becomes of the chats and the projects of a user who goes.

What works in the chats is stopped when the user is removed or switched off. Nobody sees
these chats afterwards, also nobody with an access to one. So nobody could stop an agent
there. The projects go to another user when their owner is removed.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.owners import give
from benethos_officina_server.domain.runs.line import Effect, pass_on
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.runs import stop_run
from benethos_officina_server.domain.tasks import Tasks


@dataclass(frozen=True, kw_only=True)
class ChatNews:
    """What is told of the chats of a user, once the transaction has ended."""

    # The runs that were stopped.
    stopped: Sequence[tuple[UUID, Effect]] = ()
    # The users who had an access to one of the chats and do not see it any more.
    shut_out: Collection[UUID] = ()
    # The chats that are there again for the users with an access.
    back: Collection[UUID] = ()


class ProjectsLeftError(Exception):
    """A user owns projects, and nobody is there to get them."""

    def __init__(self, count: int, *, is_named: bool) -> None:
        owns = "one project" if count == 1 else f"{count} projects"
        why = (
            "The one you named is not there or is switched off."
            if is_named
            else "Name who gets what they own."
        )
        super().__init__(f"This user owns {owns}. {why}")


class LeftBehind:
    """What belongs to users who are removed or switched off."""

    def __init__(self, live: Live, tasks: Tasks, catalog: Catalog) -> None:
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def give_projects(
        self, data: Transaction, user_id: UUID, to: UUID | None, by: UUID
    ) -> list[UUID]:
        """Give every project of a user to another one, those in the archive included.

        ``by`` is the user who does it. Both users of the projects are held, and the
        chats are not yet, since a project is held before a chat. Raise
        ``ProjectsLeftError`` when there are projects and nobody to take them. Return
        what ``tell_of_projects`` needs.
        """
        # A user is held before a project.
        is_there = to is not None and to != user_id and await data.users.hold(to)
        given = await data.projects.lock_of_owner(user_id)
        if not given:
            return []
        if to is None or not is_there:
            raise ProjectsLeftError(len(given), is_named=to is not None)
        for project in given:
            await give(data, project, to, by=by)
        return [one.id for one in given]

    async def stop_chats(self, data: Transaction, user_id: UUID, by: UUID) -> ChatNews:
        """Stop every run in the chats of a user that works or waits.

        ``by`` is the user who does it to the other one. The user is locked, and so are
        the chats. So no text comes into them meanwhile, from nobody. Return what
        ``tell`` needs.
        """
        chats = await data.chats.lock_of_user(user_id)
        stopped = []
        # The last one in a line comes first. Otherwise the end of the one at work
        # would begin the next.
        for run in reversed(await data.runs.unfinished_in(chats)):
            await data.runs.stopped_by(run.id, by)
            stopped.append((run.id, await stop_run(data, self._catalog, run)))
        accesses = await data.chat_members.to_any(chats)
        return ChatNews(stopped=stopped, shut_out={user for _, user in accesses})

    async def chats_seen_again(self, data: Transaction, user_id: UUID) -> ChatNews:
        """Find the chats that others see again, once their owner is switched on.

        Return what ``tell`` needs.
        """
        chats = await data.chats.lock_of_user(user_id)
        accesses = await data.chat_members.to_any(chats)
        return ChatNews(back={chat for chat, _ in accesses})

    def tell_of_projects(self, given: Sequence[UUID]) -> None:
        """Tell of the projects that were given away, once the transaction has ended."""
        for project_id in given:
            self._live.put(Change("project", project_id=project_id))

    async def tell(self, news: ChatNews) -> None:
        """Tell of the chats, once the transaction has ended.

        Every live connection of a user who does not see one of them any more ends. No
        news could tell the page of that user.
        """
        for run_id, effect in news.stopped:
            await pass_on(effect, run_id, self._tasks, self._live)
        for chat_id in news.back:
            self._live.put(Change("thread", thread_id=chat_id))
        for user_id in news.shut_out:
            self._live.end_connections_of(user_id)
