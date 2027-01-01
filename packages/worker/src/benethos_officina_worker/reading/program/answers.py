"""What the program says about a file. The worker reads these forms too."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypeAlias

Reason: TypeAlias = Literal[
    # It is neither a picture nor a document of a kind that is read here.
    "unknown",
    "broken",
    "password",
    # A PDF without a text.
    "scan",
    "too_large",
    # A PDF that has other pages than the one that is asked for.
    "no_page",
    # A page whose size is zero or beyond that of any paper.
    "page_size",
    # The image lacks a library.
    "library",
]


class RefusedError(Exception):
    """A file is not prepared."""

    def __init__(self, reason: Reason, pages: int | None = None) -> None:
        super().__init__(reason)
        self.reason: Reason = reason
        self.pages = pages


@dataclass(frozen=True)
class Picture:
    """A picture follows."""

    kind: Literal["image/jpeg", "image/png"]
    # The width and the height in pixels, as a person sees the picture.
    original: tuple[int, int]
    shown: tuple[int, int]
    # Whether it lay on its side or upside down, and the camera only marked that.
    turned: bool
    # How many pages the PDF has, when the picture is one of them.
    pages: int | None = None
    outcome: Literal["picture"] = "picture"


@dataclass(frozen=True)
class Document:
    """The text of a document follows."""

    kind: Literal["pdf", "word", "excel"]
    # How many pages or sheets it has. Of a Word document nobody knows the pages.
    parts: int | None
    # Whether the document goes on after the text.
    cut: bool
    # The pages of a PDF without a text, as far as the text goes.
    without_text: tuple[int, ...] = ()
    outcome: Literal["document"] = "document"


@dataclass(frozen=True)
class Refused:
    """Nothing follows."""

    reason: Reason
    # How many pages a PDF has, when that helps to ask again.
    pages: int | None = None
    outcome: Literal["refused"] = "refused"


Answer: TypeAlias = Picture | Document | Refused
