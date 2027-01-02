"""List the skills for a person, with what is wrong."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import CHAT_TYPE, DIRECTORY_TYPE, Catalog
from benethos_officina_server.domain.skills import Skill
from benethos_officina_server.shared.skill_loads import SkillLoad

# The layers above take this from here.
__all__ = [
    "ListedSkill",
    "MissingSkill",
    "SkillList",
    "SkillLists",
    "SkillLoad",
]

# The agents of these types get no skills, whatever their files say.
_WITHOUT_SKILLS: Final = (CHAT_TYPE, DIRECTORY_TYPE)


@dataclass(frozen=True, kw_only=True)
class MissingSkill:
    """A name of a skill that is not there, and the type or the project with it."""

    name: str
    type: str | None = None
    project_id: UUID | None = None
    project: str | None = None


@dataclass(frozen=True, kw_only=True)
class ListedSkill:
    skill: Skill
    # The names of the types whose agents can use it.
    types: list[str]
    newest_load: SkillLoad | None


@dataclass(frozen=True, kw_only=True)
class SkillList:
    skills: list[ListedSkill]
    # Why folders were left out, by their names.
    refused: dict[str, str]
    missing: list[MissingSkill]


class SkillLists:
    """Reads the skills and where they are named."""

    def __init__(self, database: Database, catalog: Catalog) -> None:
        self._database = database
        self._catalog = catalog

    async def every(self, *, by: UUID) -> SkillList:
        """Return the skills, with what is wrong in what the user ``by`` reads."""
        skills = self._catalog.skills
        types = [one for one in self._catalog.types if one.name not in _WITHOUT_SKILLS]
        async with self._database.transaction() as data:
            projects = await data.projects.every(by=by, archived=False)
            loads = await data.skill_loads.newest(
                [one.name for one in skills.every], by=by
            )
        missing = [
            MissingSkill(name=name, type=one.name)
            for one in types
            for name in skills.missing(one.skills)
        ]
        missing += [
            MissingSkill(name=name, project_id=one.id, project=one.name)
            for one in projects
            for name in skills.missing(one.skills)
        ]
        return SkillList(
            skills=[
                ListedSkill(
                    skill=one,
                    types=[
                        kind.name
                        for kind in types
                        if one in skills.for_type(kind, "all")
                    ],
                    newest_load=loads.get(one.name),
                )
                for one in skills.every
            ],
            refused=skills.refused,
            missing=missing,
        )
