"""The briefing of an agent in the tests of the worker."""

from __future__ import annotations

from typing import Any, Final

from benethos_officina_common.messaging.turns import Briefing
from given_messages import given

# An agent that begins, without a project and without anything that it could use.
_BEGINS: Final[dict[str, Any]] = {
    "turn": 1,
    "went_on": None,
    "task": "Look.",
    "project_id": None,
    "instructions": None,
    "record": None,
    "thread_branch": None,
    "lacks_repository": False,
    "messages": (),
    "last_step": 0,
    "last_seq": 0,
    "confirm_within": 30,
    "max_requests": 50,
    "spawns": (),
    "workflows": (),
    "workflow": None,
    "check": None,
    "results": None,
    "console": None,
}


def briefing_of(**fields: Any) -> Briefing:
    """Build the briefing of an agent that begins. It needs at least a ``type``."""
    return given(Briefing, **(_BEGINS | fields))
