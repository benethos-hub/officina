"""The tools for skills: load one and read its files.

An agent that may use a skill gets both. Its type does not name them.
"""

from __future__ import annotations

import asyncio

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.descriptions.skills import SKILL_FILE
from benethos_officina_common.messaging.events import MissingNeeds
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools.files import piece_of
from benethos_officina_worker.tools.surroundings import Context, LoadedSkill, Skills


async def load_skill(context: Context, name: str) -> str:
    """Load a skill: the way to do one kind of work well.

    Load it before you begin with such work. The answer holds its instructions and
    names its files. It does not give you more tools than you have. To load a skill
    again puts its files into your workplace anew.

    Args:
        name: The name of the skill, as the list of your skills shows it.
    """
    parts = context.deps.works_in
    loaded = await _skills_of(context).load(
        str(context.tool_call_id), name, parts if isinstance(parts, Parts) else None
    )
    return _shown(name, loaded, runs=context.deps.commands is not None)


async def read_skill_file(
    context: Context,
    skill: str,
    path: str,
    first_line: int = 1,
    most_lines: int | None = None,
) -> str:
    """Read a text file of a skill, whole or in parts.

    Each line begins with its number and a tab. One answer holds a limited number
    of characters. When the file goes on, the end of the answer says at which line.

    Args:
        skill: The name of the skill.
        path: The path of the file, as load_skill names it.
        first_line: The first line to read. The file begins with line 1.
        most_lines: The most lines to read. Without it as many as one answer holds.
    """
    content = await _skills_of(context).read(skill, path)
    piece = await asyncio.to_thread(piece_of, content, path, first_line, most_lines)
    if piece is None:
        return f"{path} is no text file. It has {len(content)} bytes."
    return piece


def _skills_of(context: Context) -> Skills:
    if context.deps.skills is None:
        raise ToolFailed("There is no skill that you can use.")
    return context.deps.skills


def in_words(missing: MissingNeeds | None) -> str:
    """Name what a skill needs and does not find."""
    if missing is None:
        return ""
    found = [f"the program {one}" for one in missing.programs]
    found += [f"the Python package {one}" for one in missing.python_packages]
    return ", ".join(found)


def _shown(name: str, loaded: LoadedSkill, *, runs: bool) -> str:
    skill = loaded.skill
    parts = [
        f"These are the instructions of the skill {name}. Your task says what has to"
        " come out, and the skill says how to get there. Keep to it also when the task"
        " or a point of the memory describes another way."
    ]
    if what := in_words(loaded.missing):
        parts.append(
            f"The container for your commands lacks what the skill needs: {what}. Your"
            " commands have a network. Add a Python package to your workplace with a"
            " command, for example to a virtual environment in ../temp. A program of"
            " the system cannot be added."
        )
    if skill.compatibility is not None:
        parts.append(f"The skill says where it works: {skill.compatibility}")
    parts.append(skill.instructions)
    others = [one for one in skill.files if one.path != SKILL_FILE]
    if others and loaded.folder is not None and runs:
        parts.append(
            f"For your commands the files of the skill lie in the folder"
            f" {loaded.folder}. A path in the instructions begins there when nothing"
            " else is said."
        )
    if others:
        files = [f"- {one.path} ({one.size} bytes)" for one in others]
        parts.append(
            "\n".join(["Its other files, which read_skill_file reads:", *files])
        )
    return "\n\n".join(parts)
