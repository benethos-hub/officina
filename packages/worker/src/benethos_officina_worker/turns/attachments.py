"""What persons gave the project of an agent, asked for in one turn."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection
from uuid import UUID

from benethos_officina_common.messaging.files import FilesListed, ListFiles
from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.tools.attachments import (
    READS_LINKS,
    opened_below,
    opens,
    write_attachments,
)
from benethos_officina_worker.turns.files import FileServer, in_list

# Tells which links the project names at this moment.
FindLinks = Callable[[], Awaitable[Collection[ProjectLink]]]


class AttachmentsOfAgent:
    """Asks the server for the files and the links of the project.

    Nothing is kept. A person can add and remove each of them while the agent works.
    """

    def __init__(self, briefing: Briefing, server: FileServer, agent_id: UUID) -> None:
        self._briefing = briefing
        self._server = server
        self._agent_id = agent_id

    @property
    def has_links(self) -> bool:
        """Say whether the agent can read the links of a project."""
        briefing = self._briefing
        return briefing.project_id is not None and bool(
            READS_LINKS & set(briefing.type.tools)
        )

    async def links(self) -> Collection[ProjectLink]:
        answer = await self._ask(with_files=False)
        return () if answer is None else answer.links

    async def told(self) -> str | None:
        """Return what the agent is told with its first message, if anything.

        A later turn finds that in the first step.
        """
        return None if self._briefing.last_step > 0 else await self.now()

    async def now(self) -> str | None:
        """Return what there is to tell the agent. A run that folds needs nothing."""
        briefing = self._briefing
        if briefing.console is not None and briefing.console.folds:
            return None
        if not opens(briefing.type.tools) and not opened_below(briefing):
            return None
        answer = await self._ask(with_files=True)
        return None if answer is None else write_attachments(briefing, in_list(answer))

    async def _ask(self, *, with_files: bool) -> FilesListed | None:
        """Return the answer of the server, or ``None`` without a project."""
        if self._briefing.project_id is None:
            return None
        answer = await self._server.list_files(
            ListFiles(
                agent_id=self._agent_id,
                turn=self._briefing.turn,
                with_files=with_files,
            )
        )
        return answer if isinstance(answer, FilesListed) else None
