"""The messages between the server and a worker, with the usual values for a test."""

from __future__ import annotations

from typing import Any, Final, TypeVar

from pydantic import BaseModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.beginnings import NewBeginning
from benethos_officina_common.messaging.chats import Talk
from benethos_officina_common.messaging.console import ConsoleBriefing
from benethos_officina_common.messaging.events import (
    AgentStartedData,
    ModelRequestedData,
    ModelRespondedData,
)
from benethos_officina_common.messaging.files import SavePart
from benethos_officina_common.messaging.memory import (
    ChangePoint,
    MarkPoint,
    TakeInPoint,
)
from benethos_officina_common.messaging.packs import SavePackPart
from benethos_officina_common.messaging.turns import (
    AddStep,
    Briefing,
    BringIn,
    BroughtIn,
    CopyClosed,
    Source,
    Step,
    StepStored,
    TypeChoice,
    Workplace,
)

Kind = TypeVar("Kind", bound=BaseModel)

# What most tests are not about. A message has no default for these, so that whoever
# builds one for real has to name them.
_USUAL: Final[dict[type[BaseModel], dict[str, Any]]] = {
    AddStep: {"meets": None},
    AgentType: {"memory": "none"},
    AgentStartedData: {"from_memory": None, "attachments": None},
    Briefing: {
        "system": None,
        "parts": None,
        "point_kinds": (),
        "files": (),
        "today": None,
        "from_memory": None,
        "writing_rules": None,
        "own_text": None,
        "answer_language": None,
        "largest_file": None,
        "files_folder": None,
        "newest_mark": 0,
        "repeat_within": None,
        "skills": (),
        "talk": None,
        "ends": None,
        "request_to_merge": None,
        "wish": None,
    },
    BringIn: {"joins": None, "in_doubt": False},
    BroughtIn: {"start": None, "files": (), "more": False},
    ChangePoint: {"text": None, "reason": None, "evidence": None},
    ConsoleBriefing: {"points": None},
    CopyClosed: {"left": ()},
    MarkPoint: {"line": ""},
    ModelRequestedData: {"purpose": None},
    ModelRespondedData: {"context_window": None, "compacts_at": None},
    NewBeginning: {"own_points": None, "numbers": (), "undecided": None},
    SavePackPart: {"left_out": (), "more_left_out": 0},
    SavePart: {"made_from": None, "as_attachment": False},
    Source: {"make": False, "largest_file": None, "start_branch": None},
    Step: {"sort": "message"},
    StepStored: {"wish": None},
    TakeInPoint: {"text": None, "reason": "", "replaces": None},
    Talk: {"said": ()},
    TypeChoice: {"tools": (), "memory": "none"},
    Workplace: {"has_copy": True, "start": None, "keeps_work": True},
}


def usual(kind: type[BaseModel], **fields: Any) -> dict[str, Any]:
    """Return the fields of a message, the usual ones for those that are not named."""
    return _USUAL[kind] | fields


def given(kind: type[Kind], **fields: Any) -> Kind:
    """Build a message. A field that is not named has its usual value."""
    return kind(**usual(kind, **fields))
