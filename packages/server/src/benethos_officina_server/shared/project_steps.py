"""What persons did with a project itself, as it is stored."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from benethos_officina_common.states import ProjectAct
from benethos_officina_server.shared.users import Named


@dataclass(frozen=True, kw_only=True)
class ProjectStep:
    """One thing that a person did with a project."""

    # It grows with every step.
    number: int
    time: datetime
    what: ProjectAct
    # The names of what it was done with, such as fields, a link or a file. The value of
    # a field never stands here. An act about a user names the access that the user got,
    # or what a project handed over is called now.
    about: tuple[str, ...]
    # Missing when nobody was signed in.
    by_user: Named | None
    # The user who got the project, or whose access it is about.
    about_user: Named | None
