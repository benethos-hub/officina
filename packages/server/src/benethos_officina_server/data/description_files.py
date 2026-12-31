"""Read files that describe something: a head of fields and a body of text."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
        # A file from elsewhere can begin with the mark of its encoding.
        text = file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise DescriptionError(f"The file {name} cannot be read.") from None
    return Description(name, *parted(text, name, _Values))


def parted(
    text: str, name: str, loader: type[yaml.BaseLoader | yaml.SafeLoader]
) -> tuple[dict[str, Any], str]:
    """Part a text into the fields of its head and its body.

    ``name`` stands for the file in the reason of a ``DescriptionError``.
    """
    lines = text.splitlines()
    if not lines or lines[0].rstrip() != _LINE:
        raise DescriptionError(f"{name} does not begin with a line {_LINE}.")
    ends = [number for number, line in enumerate(lines) if line.rstrip() == _LINE]
    if len(ends) < 2:
        raise DescriptionError(f"The head of {name} has no end.")
    try:
        head = yaml.load("\n".join(lines[1 : ends[1]]), Loader=loader)
    except _FieldError as error:
        raise DescriptionError(f"In the head of {name} {error}") from None
    except yaml.YAMLError:
        raise DescriptionError(f"The head of {name} is no YAML.") from None
    if not isinstance(head, dict) or not all(isinstance(key, str) for key in head):
        raise DescriptionError(f"The head of {name} holds no fields.")
    return head, "\n".join(lines[ends[1] + 1 :]).strip()


class _FieldError(yaml.YAMLError):
    """A field of a head cannot be used. The text is the end of a sentence."""


def refuse_unclear_fields(node: yaml.MappingNode) -> None:
    """Refuse a field without a plain name, and one that stands there twice.

    YAML would keep the last of two without a word.
    """
    names = [key.value for key, _ in node.value if isinstance(key, yaml.ScalarNode)]
    if len(names) < len(node.value):
        raise _FieldError("a field has no plain name.")
    for name in names:
        if names.count(name) > 1:
            raise _FieldError(f"the field {name} stands twice.")


class _Values(yaml.SafeLoader):
    """Reads a value such as ``true`` as what it means."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Any, Any]:
        refuse_unclear_fields(node)
        return super().construct_mapping(node, deep)
