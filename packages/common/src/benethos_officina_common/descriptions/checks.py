"""What stands between an agent and a shell command that it wants to run."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, Field

from benethos_officina_common.messages import Message
from benethos_officina_common.texts import MAX_NAMES, BoundedText, GivenId


def _is_pattern(pattern: str) -> str:
    try:
        re.compile(pattern)
    except re.error:
        raise ValueError("a pattern is no regular expression") from None
    return pattern


# A regular expression that has to fit the whole command.
Pattern = Annotated[GivenId, AfterValidator(_is_pattern)]
Patterns = Annotated[tuple[Pattern, ...], Field(max_length=MAX_NAMES)]


# The server stores it for the agents whose commands have to pass it, and reads it with
# this class. It cannot read one that names a field that is gone from here, or one that
# lacks a field without a default. Such a change raises the revision of the tables.
class Check(Message):
    name: GivenId
    # One sentence for a reader.
    description: Annotated[BoundedText, Field(min_length=1)]
    # Commands that run without the judge.
    allow: Patterns
    # Commands that never run.
    refuse: Patterns
    # The logical name of the model that judges every other command.
    judge: GivenId
    # Whether a person is asked when the judge is unsure.
    person: bool
    # What the judge is told.
    instructions: Annotated[BoundedText, Field(min_length=1)]
