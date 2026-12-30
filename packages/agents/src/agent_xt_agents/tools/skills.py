"""The tools for skills: load one and read its files.

An agent that may use a skill gets both. Its type does not name them.
"""

from __future__ import annotations

import asyncio

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.tools.files import piece_of
from agent_xt_agents.tools.surroundings import Context, Skills
from agent_xt_common.descriptions.skills import SKILL_FILE
from agent_xt_common.messaging.skills import SkillLoaded


async def load_skill(context: Context, name: str) -> str:
    """Load a skill: the way to do one kind of work well.

    Load it before you begin with such work. The answer holds its instructions and
    names its files. It does not give you more tools than you have.

    Args:
        name: The name of the skill, as the list of your skills shows it.
    """
    return _shown(name, await _skills_of(context).load(name))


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


def _shown(name: str, skill: SkillLoaded) -> str:
    parts = [f"These are the instructions of the skill {name}.", skill.instructions]
    if skill.compatibility is not None:
        parts.append(f"The skill says where it works: {skill.compatibility}")
    others = [one for one in skill.files if one.path != SKILL_FILE]
    if others:
        files = [f"- {one.path} ({one.size} bytes)" for one in others]
        parts.append(
            "\n".join(["Its other files, which read_skill_file reads:", *files])
        )
    return "\n\n".join(parts)
