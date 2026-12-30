"""List the skills for a person, with what is wrong."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from agent_xt_server.data.storage.database import Database
from agent_xt_server.domain.catalog import Catalog
from agent_xt_server.domain.skills import Skill

# The layers above take this from here.
__all__ = ["MissingSkill", "Skill", "SkillList", "SkillLists"]


@dataclass(frozen=True, kw_only=True)
class MissingSkill:
    """A name of a skill that is not there, and the type or the project with it."""

    name: str
    type: str | None = None
    project_id: UUID | None = None
    project: str | None = None


@dataclass(frozen=True, kw_only=True)
class SkillList:
    # Each with the names of the types that allow it.
    skills: list[tuple[Skill, list[str]]]
    # Why folders were left out, by their names.
    refused: dict[str, str]
    missing: list[MissingSkill]


class SkillLists:
    """Reads the skills and where they are named."""

    def __init__(self, database: Database, catalog: Catalog) -> None:
        self._database = database
        self._catalog = catalog

    async def every(self) -> SkillList:
        async with self._database.transaction() as data:
            projects = await data.projects.every(archived=False)
        skills, types = self._catalog.skills, self._catalog.types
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
                (one, [kind.name for kind in types if one in skills.of(kind.skills)])
                for one in skills.every
            ],
            refused=skills.refused,
            missing=missing,
        )
