"""The console of a project: the thread in which its coordinator works."""

from __future__ import annotations

from uuid import UUID, uuid4

from benethos_officina_common.states import Author, ThreadKind
from benethos_officina_server.shared.projects import NewThread


def new_console(project_id: UUID) -> NewThread:
    """Return the console of a new project."""
    return NewThread(
        id=uuid4(),
        project_id=project_id,
        title="Console",
        short="console",
        kind=ThreadKind.CONSOLE,
        opened_by=Author.SERVER,
    )
