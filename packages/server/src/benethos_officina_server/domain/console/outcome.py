"""What becomes of a request of a coordinator."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from benethos_officina_server.shared.projects import Thread


class NotDoneError(Exception):
    """Something cannot be done. The text tells the coordinator why.

    Nothing was changed then.
    """


@dataclass(frozen=True)
class Outcome:
    """What the coordinator is told, and what changed."""

    text: str
    # Runs that are new or begin now.
    runs: tuple[UUID, ...] = ()
    # The run with an agent that got a text.
    written_to: UUID | None = None
    # A thread that is new or changed.
    thread: Thread | None = None
    # A project whose settings or files changed.
    project_id: UUID | None = None
