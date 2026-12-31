"""What an agent that answers in a chat gets of the talk before."""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import Field

from benethos_officina_common.messages import Message
from benethos_officina_common.texts import BoundedText, TextWithFiles

# The most texts and the most characters of a talk that go to an agent. Without the
# second one a message can be larger than NATS carries.
MAX_SAID: Final = 1_000
MAX_TALK: Final = 100_000


class Said(Message):
    """One text of a chat."""

    by: Literal["person", "agent"]
    text: TextWithFiles
    # What the agent used for an answer, as the server wrote it down. The calls of the
    # tools themselves are not part of a talk.
    used: Annotated[BoundedText, Field(min_length=1)] | None = None


class Talk(Message):
    """What was said in a chat before the text that an agent answers now."""

    # The oldest text comes first.
    said: Annotated[tuple[Said, ...], Field(max_length=MAX_SAID)] = ()
    # What stands for the texts before these. The agent of an earlier run wrote it.
    summary: Annotated[BoundedText, Field(min_length=1)] | None = None
    # Whether older texts are missing here, and no summary stands for them.
    begins_later: bool = False
    # Whether the run writes the next summary, out of all that stands here. It has at
    # most so many characters then.
    folds_to_size: Annotated[int, Field(gt=0)] | None = None
