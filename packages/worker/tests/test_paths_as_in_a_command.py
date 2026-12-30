"""An agent names a file to a tool as it does in a command."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_worker.shared.parts import Parts, part_in
from benethos_officina_worker.tools.changes import change_file, write_file
from benethos_officina_worker.tools.files import list_folder, read_file
from benethos_officina_worker.tools.surroundings import Surroundings


class Context:
    """What a tool sees of the run of its agent."""

    def __init__(self, works_in: Path | Parts) -> None:
        no_tree: Any = None
        self.deps = Surroundings(works_in, no_tree)


def _workplace(folder: Path, *, has_copy: bool = True) -> Parts:
    folder.mkdir(exist_ok=True)
    parts = Parts(folder, has_copy=has_copy)
    parts.make()
    (parts.temp / "notes.txt").write_text("in between")
    if has_copy:
        (folder / "working-copy" / ".git").mkdir(parents=True)
        (parts.working_copy / "notes.txt").write_text("in the copy")
    return parts


@pytest.mark.parametrize(
    ("path", "part"),
    [
        ("../temp/notes.txt", "temp"),
        ("./../temp//notes.txt", "temp"),
        ("../temp", "temp"),
        ("../working-copy/notes.txt", "working-copy"),
        ("../skills/letter/SKILL.md", None),
        ("../temporary/notes.txt", None),
        ("../../temp/notes.txt", None),
        ("temp/notes.txt", None),
        ("/workplace/temp/notes.txt", None),
        ("..", None),
        ("", None),
    ],
)
def test_a_path_names_a_part_beside_the_working_directory(
    path: str, part: str | None
) -> None:
    assert part_in(path) == part


async def test_the_tools_take_the_path_of_a_command(tmp_path: Path) -> None:
    parts = _workplace(tmp_path)
    context: Any = Context(parts)
    assert await read_file(context, "../temp/notes.txt") == "1\tin between"
    # The answers name the file as the agent did.
    said = await write_file(context, "../temp/venv/check.py", "print(1)")
    assert said == "../temp/venv/check.py was made."
    assert (parts.temp / "venv" / "check.py").read_text() == "print(1)"
    said = await change_file(context, "../temp/notes.txt", "between", "the middle")
    assert said == "../temp/notes.txt was changed."
    assert await list_folder(context, "../temp") == "notes.txt (13 bytes)\nvenv/"
    assert await list_folder(context, "../temp/venv") == "check.py (8 bytes)"
    # It is the same file with the name of the part as the place.
    assert await read_file(context, "notes.txt", place="temp") == "1\tin the middle"
    assert await read_file(context, "../temp/notes.txt", place="temp") == (
        "1\tin the middle"
    )
    assert await read_file(context, "../working-copy/notes.txt") == "1\tin the copy"
    with pytest.raises(ToolFailed, match=r"There is no file \.\./temp/gone\.txt\."):
        await read_file(context, "../temp/gone.txt")


@pytest.mark.parametrize(
    "path",
    [
        "../notes.txt",
        "../skills/notes.txt",
        "../.cache/notes.txt",
        "../temp/../notes.txt",
        "../temp/../working-copy/notes.txt",
        "../temp/../../notes.txt",
        "../working-copy/../temp/notes.txt",
    ],
)
async def test_such_a_path_leads_nowhere_else(path: str, tmp_path: Path) -> None:
    parts = _workplace(tmp_path / "workplace")
    for folder in (tmp_path, parts.folder, parts.skills, parts.folder / ".cache"):
        (folder / "notes.txt").write_text("private")
    before = {file: file.read_text() for file in tmp_path.rglob("*.txt")}
    context: Any = Context(parts)
    for call in (
        read_file(context, path),
        list_folder(context, path),
        write_file(context, path, "words"),
        change_file(context, path, "private", "words"),
    ):
        with pytest.raises(ToolFailed, match="outside the working directory"):
            await call
    assert {file: file.read_text() for file in tmp_path.rglob("*.txt")} == before


async def test_such_a_path_does_not_reach_the_files_of_git(tmp_path: Path) -> None:
    context: Any = Context(_workplace(tmp_path))
    with pytest.raises(ToolFailed, match="belongs to Git"):
        await write_file(context, "../working-copy/.git/config", "words")


async def test_a_workplace_without_a_copy_has_one_part_to_name(tmp_path: Path) -> None:
    context: Any = Context(_workplace(tmp_path, has_copy=False))
    assert await read_file(context, "../temp/notes.txt") == "1\tin between"
    assert await read_file(context, "notes.txt") == "1\tin between"
    with pytest.raises(ToolFailed, match="has no working copy"):
        await write_file(context, "../working-copy/notes.txt", "words")


async def test_an_agent_without_a_workplace_names_no_part(tmp_path: Path) -> None:
    parts = _workplace(tmp_path)
    context: Any = Context(parts.working_copy)
    with pytest.raises(ToolFailed, match="outside the working directory"):
        await read_file(context, "../temp/notes.txt")
