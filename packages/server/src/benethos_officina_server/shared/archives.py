"""What a person takes along beside the files of a project."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TextFile:
    """A text that gets a file of its own in an archive."""

    # From the top of the archive, with "/" between the parts.
    path: str
    time: datetime
    text: str


@dataclass(frozen=True)
class PartOfArchive:
    """Something of a project that goes along as texts."""

    # What the description of the project says about it, as Markdown.
    about: str
    files: AsyncIterator[TextFile]
