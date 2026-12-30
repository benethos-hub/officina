"""Read the folder of a skill: the head and the text of its file, and all its files."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from benethos_officina_server.data.description_files import DescriptionError

_LINE = "---"
_LEFT_OUT = frozenset({".git", "__pycache__"})


@dataclass(frozen=True)
class SkillFolder:
    # Every value is a text, or a list or a table of texts.
    head: dict[str, Any]
    body: str
    # The content of each file by its path, with "/" between the parts.
    files: dict[str, bytes]


def skill_folders(folder: Path) -> list[Path]:
    """Return the folders of the skills, by name. Without a folder there is none."""
    if not folder.is_dir():
        return []
    return sorted(one for one in folder.iterdir() if one.is_dir())


def read_skill_folder(
    folder: Path,
    described_in: str,
    *,
    most_files: int,
    most_bytes: int,
    most_characters: int,
) -> SkillFolder:
    """Read a skill, or raise ``DescriptionError`` with the reason alone.

    ``most_characters`` counts for the file that describes the skill.
    """
    files: dict[str, bytes] = {}
    room = most_bytes
    try:
        for path in _files_of(folder, most_files):
            room -= path.stat().st_size
            if room < 0:
                raise DescriptionError(
                    f"Its files have more than {most_bytes // 1_000_000} MB together."
                )
            files[path.relative_to(folder).as_posix()] = path.read_bytes()
    except OSError:
        raise DescriptionError("One of its files cannot be read.") from None
    if described_in not in files:
        raise DescriptionError(f"It has no file {described_in}.")
    text = _text(files[described_in], described_in)
    if len(text) > most_characters:
        raise DescriptionError(
            f"{described_in} has more than {most_characters} characters."
        )
    head, body = _parted(text, described_in)
    return SkillFolder(head, body, files)


def _files_of(folder: Path, most: int) -> list[Path]:
    """Return the files below a folder. A link could lead out of it."""
    found: list[Path] = []
    for above, folders, names in os.walk(folder, onerror=_raise):
        # What Git and Python leave behind does not belong to the skill.
        folders[:] = sorted(one for one in folders if one not in _LEFT_OUT)
        names = [one for one in names if one not in _LEFT_OUT]
        for name in (*folders, *names):
            path = Path(above) / name
            if path.is_symlink() or path.is_junction():
                raise DescriptionError(f"{name} is a link.")
            if name in names and not path.is_file():
                raise DescriptionError(f"{name} is no plain file.")
        found += [Path(above) / name for name in names]
        if len(found) > most:
            raise DescriptionError(f"It has more than {most} files.")
    return sorted(found)


def _raise(error: OSError) -> None:
    raise error


def _text(content: bytes, name: str) -> str:
    try:
        # A file from elsewhere can begin with the mark of its encoding.
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DescriptionError(f"{name} is no text in UTF-8.") from None


def _parted(text: str, name: str) -> tuple[dict[str, Any], str]:
    lines = text.splitlines()
    if not lines or lines[0].rstrip() != _LINE:
        raise DescriptionError(f"{name} does not begin with a line {_LINE}.")
    ends = [number for number, line in enumerate(lines) if line.rstrip() == _LINE]
    if len(ends) < 2:
        raise DescriptionError(f"The head of {name} has no end.")
    try:
        head = yaml.load("\n".join(lines[1 : ends[1]]), Loader=_Texts)
    except yaml.YAMLError:
        raise DescriptionError(f"The head of {name} is no YAML.") from None
    if not isinstance(head, dict):
        raise DescriptionError(f"The head of {name} holds no fields.")
    return head, "\n".join(lines[ends[1] + 1 :]).strip()


class _Texts(yaml.BaseLoader):
    """Reads every value as the text that stands there and refuses a field twice.

    A name such as ``no`` or a version such as ``1.0`` stays as it was written.
    """

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[Any, Any]:
        names = [self.construct_object(key, deep=True) for key, _ in node.value]
        for name in names:
            if not isinstance(name, str):
                raise DescriptionError("A field of the head has no plain name.")
            if names.count(name) > 1:
                raise DescriptionError(f"The field {name} stands in the head twice.")
        return super().construct_mapping(node, deep=True)
