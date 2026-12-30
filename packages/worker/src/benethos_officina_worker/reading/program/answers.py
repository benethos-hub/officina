"""What the program says about a file. The worker reads these forms too."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

type Reason = Literal[
    # It is neither a picture nor a document of a kind that is read here.
    "unknown",
    "broken",
    "password",
    # A PDF without a text.
    "scan",
    "too_large",
    # The image lacks a library.
    "library",
]


class RefusedError(Exception):
    """A file is not prepared."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason: Reason = reason


@dataclass(frozen=True)
class Picture:
    """A picture follows."""

    kind: Literal["image/jpeg", "image/png"]
    # The width and the height in pixels, as a person sees the picture.
    original: tuple[int, int]
    shown: tuple[int, int]
    # Whether it lay on its side or upside down, and the camera only marked that.
    turned: bool
    outcome: Literal["picture"] = "picture"


@dataclass(frozen=True)
class Document:
    """The text of a document follows."""

    kind: Literal["pdf", "word", "excel"]
    # How many pages or sheets it has. Of a Word document nobody knows the pages.
    parts: int | None
    # Whether the document goes on after the text.
    cut: bool
    outcome: Literal["document"] = "document"


@dataclass(frozen=True)
class Refused:
    """Nothing follows."""

    reason: Reason
    outcome: Literal["refused"] = "refused"


type Answer = Picture | Document | Refused
