"""What the head of a skill can say, and which skills a type or a project allows.

A skill has the format of Agent Skills: a folder with a file ``SKILL.md``.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import AfterValidator, Field

from benethos_officina_common.texts import BoundedText, LongText, PaperPath

SKILL_FILE: Final = "SKILL.md"
MAX_INSTRUCTIONS: Final = 50_000
# The head and the instructions together.
MAX_SKILL_FILE: Final = 60_000
MAX_FILES: Final = 200
# In bytes, over all files of a skill.
MAX_SKILL: Final = 10_000_000

# The folder of the skill has this name too.
SkillName = Annotated[str, Field(max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
SkillDescription = Annotated[BoundedText, Field(min_length=1, max_length=1024)]
Compatibility = Annotated[BoundedText, Field(max_length=500)]
SkillInstructions = Annotated[
    LongText, Field(min_length=1, max_length=MAX_INSTRUCTIONS)
]
# A file of a skill, with "/" between the parts. It begins at the folder of the skill.
SkillPath = PaperPath
# What a skill needs. None of these reads like an option of a command.
ProgramName = Annotated[
    str, Field(max_length=100, pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.+-]*$")
]
PackageName = Annotated[
    str, Field(max_length=100, pattern=r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$")
]
Programs = Annotated[tuple[ProgramName, ...], Field(max_length=50)]
Packages = Annotated[tuple[PackageName, ...], Field(max_length=50)]


def _no_twice(names: tuple[str, ...]) -> tuple[str, ...]:
    if len(set(names)) < len(names):
        raise ValueError("a skill stands there twice")
    return names


# The skills that a type or a project allows: all, or those that it names.
AllowedSkills = (
    Literal["all"]
    | Annotated[tuple[SkillName, ...], Field(max_length=200), AfterValidator(_no_twice)]
)
