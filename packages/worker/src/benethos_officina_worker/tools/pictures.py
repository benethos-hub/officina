"""The pictures that an agent gets to see."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import BinaryImage

from benethos_officina_worker.reading.reader import BY_COMMAND, MOST_PICTURES


@dataclass(frozen=True)
class Origin:
    """What a picture was made from. A stored step holds this and not the picture."""

    # The name of a file of the project. Of any other file it is the path, as the agent
    # gave it.
    file: str
    # Missing for a file that is not kept in versions.
    version: int | None
    # Of the file. When one is removed, a new one can take its name and its version.
    file_checksum: str
    # Of what the model got.
    checksum: str
    # The place in which the path begins, when the agent named one.
    place: str | None = None
    # Of a PDF, when the picture shows one page of it.
    page: int | None = None

    @property
    def name(self) -> str:
        """What an agent is told that it sees."""
        return self.file if self.page is None else f"Page {self.page} of {self.file}"


@dataclass
class Pictures:
    """How many pictures an agent has got. After a compaction the count begins again."""

    # Whether its model takes any.
    sees: bool = False
    count: int = 0

    def take(self, name: str) -> None:
        """Count one more, or raise ``ToolFailed`` when the agent does not get it."""
        if not self.sees:
            raise ToolFailed(
                f"{name} is a picture, and your model takes none. {BY_COMMAND}"
            )
        if self.count >= MOST_PICTURES:
            raise ToolFailed(
                f"You have got {MOST_PICTURES} pictures, and an agent gets no more. Say"
                f" in your answer that you have not seen {name}."
            )
        self.count += 1


def picture_of(origin: Origin, kind: str, data: bytes) -> BinaryImage:
    """Return a picture for a model. It names the file that it was made from."""
    return BinaryImage(data, media_type=kind, vendor_metadata=asdict(origin))


def origin_of(item: object) -> Origin | None:
    """Return the file that a picture was made from, if a tool made it."""
    if not isinstance(item, BinaryImage) or not item.vendor_metadata:
        return None
    try:
        return Origin(**item.vendor_metadata)
    except TypeError:
        return None


def checksum_of(content: bytes) -> str:
    return sha256(content).hexdigest()
