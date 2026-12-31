"""What a person asks of a console beside writing to it."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.states import ThreadKind
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.folding import (
    FoldRefusedError,
    fold_on_request,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.runs.line import tell_others
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.tasks import Tasks

# The layers above take this from here.
__all__ = ["ConsoleByPerson", "FoldRefusedError"]


class ConsoleByPerson:
    """Enters runs in a console that a person asked for without a text of a task."""

    def __init__(
        self, database: Database, live: Live, tasks: Tasks, catalog: Catalog
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog

    async def fold(
        self, project_id: UUID, keep: str | None, *, by: UUID | None = None
    ) -> UUID:
        """Have the conversation of a console summed up. Return the run that does it.

        ``by`` is the user who asks. Raise
        ``UnknownProjectError`` and what ``fold_on_request`` raises.
        """
        async with self._database.transaction() as data:
            # An archiving of the project waits, or is waited for.
            project = await data.projects.lock(project_id)
            if project is None:
                raise UnknownProjectError(str(project_id))
            if project.archived_at is not None:
                raise FoldRefusedError("The project is archived.")
            line = await data.threads.of_project(project_id)
            found = next(one for one in line if one.kind == ThreadKind.CONSOLE)
            console = await data.threads.lock(found.id)
            if console is None:
                raise UnknownProjectError(str(project_id))
            run_id = await fold_on_request(data, self._catalog, console, keep, by)
        await tell_others((run_id,), self._tasks, self._live)
        return run_id
