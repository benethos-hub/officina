"""What a person takes along beside the files of a project."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from benethos_officina_common.forms_of_secrets import strike_secrets


@dataclass(frozen=True)
class TextFile:
    """A text that gets a file of its own in an archive."""

    # From the top of the archive, with "/" between the parts.
    path: str
    time: datetime
    # A long one comes in pieces. They are taken before the next file is asked for.
    text: str | AsyncIterator[str]


@dataclass(frozen=True)
class PartOfArchive:
    """Something of a project that goes along as texts."""

    name: str
    # What the description of the project says about it, as Markdown.
    about: str
    files: AsyncIterator[TextFile]


def struck(value: Any) -> Any:
    """Strike the secrets in every text of a value, however deep it lies."""
    if isinstance(value, str):
        return strike_secrets(value)
    if isinstance(value, dict):
        return {name: struck(one) for name, one in value.items()}
    if isinstance(value, list):
        return [struck(one) for one in value]
    return value


def quoted(text: str, indent: str = "") -> str:
    """Set a text apart, so that nothing in it reads like a part of the file."""
    return "\n".join(f"{indent}> {line}".rstrip() for line in text.splitlines())
