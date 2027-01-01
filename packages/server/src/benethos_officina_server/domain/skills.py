"""The skills that the server knows, and which of them an agent may use.

They are read once, at the start of the server. One that is wrong is left out and
named. It does not stop the start.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Final

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.skills import (
    MAX_FILES,
    MAX_INSTRUCTIONS,
    MAX_SKILL,
    MAX_SKILL_FILE,
    SKILL_FILE,
    AllowedSkills,
    Compatibility,
    Packages,
    Programs,
    SkillDescription,
    SkillInstructions,
    SkillName,
    SkillPath,
)
from benethos_officina_common.messaging.skills import SkillInList
from benethos_officina_server.data.description_files import DescriptionError
from benethos_officina_server.data.skill_folders import read_skill_folder, skill_folders

# The most characters of the list that comes with a task.
_LIST: Final = 8_000
_PATHS: TypeAdapter[tuple[str, ...]] = TypeAdapter(tuple[SkillPath, ...])


def _words(text: object) -> object:
    return tuple(text.split()) if isinstance(text, str) else text


class _Needs(BaseModel):
    """What the head tells this system. Other keys belong to others."""

    model_config = ConfigDict(extra="ignore")

    programs: Annotated[Programs, BeforeValidator(_words)] = Field(
        default=(), alias="officina-programs"
    )
    python_packages: Annotated[Packages, BeforeValidator(_words)] = Field(
        default=(), alias="officina-python-packages"
    )
    network: bool = Field(default=False, alias="officina-network")


class _SkillHead(BaseModel):
    """The fields that count. A skill for another system can have more."""

    model_config = ConfigDict(extra="ignore")

    name: SkillName
    description: SkillDescription
    compatibility: Compatibility | None = None
    metadata: _Needs = _Needs()
    instructions: SkillInstructions


@dataclass(frozen=True, kw_only=True)
class Skill:
    name: str
    description: str
    instructions: str
    # What it says itself about where it works. No code acts on it.
    compatibility: str | None = None
    # What its programs need of the place where they run.
    programs: tuple[str, ...] = ()
    python_packages: tuple[str, ...] = ()
    network: bool = False
    # The content of each file by its path.
    files: Mapping[str, bytes] = field(default_factory=dict)


class Skills:
    """The skills by their names, and why others were left out, by their folders."""

    def __init__(
        self, skills: Sequence[Skill] = (), refused: Mapping[str, str] | None = None
    ) -> None:
        self.every = tuple(sorted(skills, key=lambda one: one.name))
        self.refused = dict(refused or {})

    def missing(self, allowed: AllowedSkills) -> list[str]:
        """Return the names for which there is no skill."""
        known = {one.name for one in self.every}
        return [] if allowed == "all" else [one for one in allowed if one not in known]

    def for_type(self, kind: AgentType, of_project: AllowedSkills) -> list[Skill]:
        """Return the skills that agents of a type can use in a project, by name.

        The type and the project both have to allow one. Without a network for its
        commands an agent gets none that needs it.
        """
        return [
            one
            for one in self.every
            if all(
                names == "all" or one.name in names
                for names in (kind.skills, of_project)
            )
            and (kind.network or not one.network)
        ]


def in_a_list(skills: Sequence[Skill]) -> tuple[SkillInList, ...]:
    """Describe skills to an agent. One that does not fit has its name alone."""
    room = _LIST - sum(len(f"- {one.name}\n") for one in skills)
    listed = []
    for one in skills:
        size = len(f": {one.description}")
        fits = size <= room
        room -= size if fits else 0
        listed.append(
            SkillInList(name=one.name, description=one.description if fits else None)
        )
    return tuple(listed)


def read_skills(folder: Path) -> Skills:
    """Read every skill in a folder."""
    skills, refused = [], {}
    for one in skill_folders(folder):
        try:
            skills.append(_skill(one))
        except DescriptionError as error:
            refused[one.name] = str(error)
    return Skills(skills, refused)


def _skill(folder: Path) -> Skill:
    found = read_skill_folder(
        folder,
        SKILL_FILE,
        most_files=MAX_FILES,
        most_bytes=MAX_SKILL,
        most_characters=MAX_SKILL_FILE,
    )
    try:
        _PATHS.validate_python(tuple(found.files))
    except ValidationError:
        raise DescriptionError("A file has a name that cannot be used.") from None
    try:
        head = _SkillHead.model_validate(found.head | {"instructions": found.body})
    except ValidationError as error:
        raise DescriptionError(_about(error)) from None
    if head.name != folder.name:
        raise DescriptionError(f"Its name is {head.name}, and not that of its folder.")
    return Skill(
        name=head.name,
        description=head.description,
        instructions=head.instructions,
        compatibility=head.compatibility or None,
        programs=head.metadata.programs,
        python_packages=head.metadata.python_packages,
        network=head.metadata.network,
        files=found.files,
    )


def _about(error: ValidationError) -> str:
    """Name the first field that is wrong and why."""
    first = error.errors(include_input=False, include_url=False)[0]
    # The number of an entry says nothing to a person.
    named = [one for one in first["loc"] if isinstance(one, str)]
    if named == ["instructions"]:
        if first["type"] == "too_long":
            most = f"more than {MAX_INSTRUCTIONS} characters"
            return f"The text of {SKILL_FILE} below its head has {most}."
        return f"{SKILL_FILE} holds no text that can be used below its head."
    return f"The field {' '.join(named)} is wrong: {first['msg']}."
