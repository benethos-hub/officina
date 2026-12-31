"""The requests of a worker that packs the repository of a project.

A person takes the pack along. It holds the files of one commit, without their history.
It is larger than one message, so it travels in parts, one request for each.

Every request here is safe to repeat. The same request gives the same answer.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal, Self
from uuid import UUID

from pydantic import Field, TypeAdapter, model_validator

from benethos_officina_common.messages import Message, Refused
from benethos_officina_common.messaging.events import Count, Number, UtcTime
from benethos_officina_common.messaging.files import FILE_PART, PathOfCopy, parts_of
from benethos_officina_common.texts import AnyBranch, Commit

# Why a worker made no pack. The server words it for a person.
WhyNoPack = Literal[
    # The worker has no repository of this name.
    "no_repository",
    # The branch is not there.
    "no_commit",
    # The project has a remote, and this worker has fetched nothing from it yet.
    "never_fetched",
    # It has more bytes than the task allows.
    "too_large",
    "broken",
]


# So many entries that are not in a pack are named. Of the others only their number is
# told.
MAX_LEFT_OUT: Final = 50

# What an entry of a commit is that no pack holds: a repository inside of this one, a
# link that leads out of it, or a name that is not safe to unpack.
WhatIsLeftOut = Literal["repository", "link", "unsafe_name"]


class LeftOut(Message):
    """An entry of the commit that is not in the pack."""

    path: PathOfCopy
    what: WhatIsLeftOut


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
    committed_at: UtcTime
    # Missing when the commit itself is checked out.
    branch: AnyBranch | None
    # What of the commit is not in the pack, and how many more there are.
    left_out: Annotated[tuple[LeftOut, ...], Field(max_length=MAX_LEFT_OUT)] = ()
    more_left_out: Count = 0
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
