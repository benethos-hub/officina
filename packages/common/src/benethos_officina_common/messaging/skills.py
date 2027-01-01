"""The skills that an agent can load, and the requests for them.

A file of a skill can be larger than one message, so it travels in parts.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from benethos_officina_common.descriptions.skills import (
    MAX_FILES,
    MAX_SKILL,
    Compatibility,
    Packages,
    Programs,
    SkillDescription,
    SkillInstructions,
    SkillName,
    SkillPath,
)
from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.event_data import Number
from benethos_officina_common.messaging.tree import NotAllowed


class SkillInList(Message):
    """A skill that an agent may use."""

    name: SkillName
    # Missing when the list has no more room for it.
    description: SkillDescription | None


class SkillFile(Message):
    path: SkillPath
    # In bytes.
    size: Annotated[int, Field(ge=0, le=MAX_SKILL)]


class LoadSkill(Message):
    """An agent loads a skill."""

    agent_id: UUID
    turn: Number
    name: SkillName


class SkillLoaded(Message):
    outcome: Literal["loaded"] = "loaded"
    instructions: SkillInstructions
    # What it says itself about where it works.
    compatibility: Compatibility | None
    # What it needs of the place where its programs run.
    programs: Programs
    python_packages: Packages
    # The file with the instructions is one of them.
    files: Annotated[tuple[SkillFile, ...], Field(max_length=MAX_FILES)]


class ReadSkillPart(Message):
    """A worker asks for a part of a file of a skill."""

    agent_id: UUID
    turn: Number
    name: SkillName
    path: SkillPath
    number: Number


class SkillPartRead(Message):
    outcome: Literal["read"] = "read"
    file: SkillFile
    content: bytes


LoadSkillAnswer = Annotated[
    SkillLoaded | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
LOAD_SKILL_ANSWER: TypeAdapter[LoadSkillAnswer] = TypeAdapter(LoadSkillAnswer)
ReadSkillAnswer = Annotated[
    SkillPartRead | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
READ_SKILL_ANSWER: TypeAdapter[ReadSkillAnswer] = TypeAdapter(ReadSkillAnswer)
