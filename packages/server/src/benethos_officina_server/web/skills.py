"""The request that lists the skills."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import FastAPI

from benethos_officina_common.skills import (
    MissingSkill,
    RefusedSkill,
    Skill,
    SkillList,
    SkillLoad,
    UnmetNeeds,
)
from benethos_officina_server.domain.projects import skills
from benethos_officina_server.web.asking import By


def add_skill_routes(app: FastAPI, lists: skills.SkillLists) -> None:
    """Add the request that lists the skills."""

    @app.get("/api/skills")
    async def list_skills(by: By) -> SkillList:
        """List the skills that the server read when it started.

        `refused` holds the folders that it could not use, with the reason. `missing`
        holds the names in a type or in a project for which there is no skill.
        """
        found = await lists.every(by=by)
        return SkillList(
            skills=[_skill_sent(one) for one in found.skills],
            refused=[
                RefusedSkill(folder=folder, reason=reason)
                for folder, reason in found.refused.items()
            ],
            missing=[MissingSkill(**asdict(one)) for one in found.missing],
        )


def _skill_sent(one: skills.ListedSkill) -> Skill:
    skill = one.skill
    return Skill(
        name=skill.name,
        description=skill.description,
        compatibility=skill.compatibility,
        programs=list(skill.programs),
        python_packages=list(skill.python_packages),
        files=len(skill.files),
        size=sum(map(len, skill.files.values())),
        types=one.types,
        newest_load=None if one.newest_load is None else _load_sent(one.newest_load),
    )


def _load_sent(load: skills.SkillLoad) -> SkillLoad:
    missing = UnmetNeeds(
        programs=list(load.programs), python_packages=list(load.python_packages)
    )
    return SkillLoad(
        time=load.time,
        run_id=load.run_id,
        agent_id=load.agent_id,
        loaded=load.loaded,
        missing=missing if load.looked else None,
    )
