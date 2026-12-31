"""The requests of a worker that packs the repository of a project.

A person takes the pack along. It holds the files of one commit, without their history.
It is larger than one message, so it travels in parts, one request for each.

Every request here is safe to repeat. The same request gives the same answer.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, TypeAdapter, model_validator

from benethos_officina_common.messages import Message, Refused
from benethos_officina_common.messaging.events import Commit, Count, Number
from benethos_officina_common.messaging.files import FILE_PART, parts_of
from benethos_officina_common.texts import AnyBranch

# Why a worker made no pack. The server words it for a person.
WhyNoPack = Literal[
    # The worker has no repository of this name.
    "no_repository",
    # The branch is not there, or nobody has fetched from the remote yet.
    "no_commit",
    # It has more bytes than the task allows.
    "too_large",
    "broken",
]


class _OfPack(Message):
    """What a worker says about a pack that it makes."""

    # The id of the task.
    pack: UUID
    # How often the task was handed to a worker, this time included. Two workers can
    # have it at once after a silence. The later one counts.
    attempt: Number


class BeginPack(_OfPack):
    """A worker that took the task says that it packs now."""


class SavePackPart(_OfPack):
    """A worker hands over a part of a pack.

    The parts come in their order. With the first one the parts of an earlier attempt
    go. With the last one the pack is ready.
    """

    # What was packed. These are the same with every part.
    commit: Commit
    # Missing when the commit itself is checked out.
    branch: AnyBranch | None
    # How many entries of the commit are not in the pack: a repository inside of this
    # one, a link that leads out of it, and a name that is not safe to unpack.
    left_out: Count
    # Of the whole pack, in bytes.
    size: Number
    number: Number
    content: bytes

    @model_validator(mode="after")
    def _has_its_length(self) -> Self:
        before = (self.number - 1) * FILE_PART
        if self.number > parts_of(self.size):
            raise ValueError("the pack has no such part")
        if len(self.content) != min(FILE_PART, self.size - before):
            raise ValueError("the part has another length")
        return self


class PackFailed(_OfPack):
    """A worker says that there will be no pack. The task is not to come again."""

    reason: WhyNoPack
    # How many bytes it would have, when it is too large and the worker knows it.
    size: Number | None = None


class PackNoted(Message):
    """The worker goes on, or it is done."""

    outcome: Literal["noted"] = "noted"


class PackNotWanted(Message):
    """Nobody waits for the pack any more, or another worker makes it.

    The worker stops and confirms the task.
    """

    outcome: Literal["not_wanted"] = "not_wanted"


# All three requests have the same answers.
PackAnswer = Annotated[
    PackNoted | PackNotWanted | Refused, Field(discriminator="outcome")
]
PACK_ANSWER: TypeAdapter[PackAnswer] = TypeAdapter(PackAnswer)
