"""The request that lists the skills."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import FastAPI

from agent_xt_common.skills import MissingSkill, RefusedSkill, Skill, SkillList
from agent_xt_server.domain.projects.skills import SkillLists


def add_skill_routes(app: FastAPI, skills: SkillLists) -> None:
    """Add the request that lists the skills."""

    @app.get("/api/skills")
    async def list_skills() -> SkillList:
        """List the skills that the server read when it started.

        `refused` holds the folders that it could not use, with the reason. `missing`
        holds the names in a type or in a project for which there is no skill.
        """
        found = await skills.every()
        return SkillList(
            skills=[
                Skill(
                    name=one.name,
                    description=one.description,
                    compatibility=one.compatibility,
                    programs=list(one.programs),
                    python_packages=list(one.python_packages),
                    files=len(one.files),
                    size=sum(map(len, one.files.values())),
                    types=types,
                )
                for one, types in found.skills
            ],
            refused=[
                RefusedSkill(folder=folder, reason=reason)
                for folder, reason in found.refused.items()
            ],
            missing=[MissingSkill(**asdict(one)) for one in found.missing],
        )
