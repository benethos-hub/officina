"""Read files that describe something: a head of fields and a body of text."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

_LINE = "---"


class DescriptionError(Exception):
    """A file cannot be used. The text names the file and what is wrong."""


@dataclass(frozen=True)
class Description:
    # The name of the folder and of the file, for a sentence about it.
    file: str
    head: dict[str, object]
    body: str


def read_folder(folder: Path) -> list[Description]:
    """Read every Markdown file of a folder, in the order of their names."""
    if not folder.is_dir():
        raise DescriptionError(f"There is no folder {folder}.")
    return [read_file(file) for file in sorted(folder.glob("*.md"))]


def read_file(file: Path) -> Description:
    name = f"{file.parent.name}/{file.name}"
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        raise DescriptionError(f"The file {name} cannot be read.") from None
    if not lines or lines[0] != _LINE or _LINE not in lines[1:]:
        raise DescriptionError(
            f"The file {name} has no head between two lines {_LINE}."
        )
    end = lines.index(_LINE, 1)
    try:
        head = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError:
        raise DescriptionError(f"The head of the file {name} is no YAML.") from None
    if not isinstance(head, dict) or not all(isinstance(key, str) for key in head):
        raise DescriptionError(f"The head of the file {name} holds no fields.")
    return Description(name, head, "\n".join(lines[end + 1 :]).strip())
