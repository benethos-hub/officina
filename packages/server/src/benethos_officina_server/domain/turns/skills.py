"""Hand a skill to an agent that may use it."""

from __future__ import annotations

from uuid import UUID

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.files import FILE_PART, parts_of
from benethos_officina_common.messaging.skills import (
    LoadSkill,
    ReadSkillPart,
    SkillFile,
    SkillLoaded,
    SkillPartRead,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.states import has_turn
from benethos_officina_server.domain.skills import Skill
from benethos_officina_server.shared.projects import Project
from benethos_officina_server.shared.runs import Agent


def skills_for(catalog: Catalog, agent: Agent, project: Project | None) -> list[Skill]:
    """Return the skills that an agent can use. Without a project its type decides."""
    of_project = "all" if project is None else project.skills
    return catalog.skills.for_type(agent.type, of_project)


class SkillsOfAgents:
    """Answers what a worker asks about skills.

    A skill that an agent may not use gets the same answer as one that is not there.
    """

    def __init__(self, database: Database, catalog: Catalog) -> None:
        self._database = database
        self._catalog = catalog

    async def load(self, request: LoadSkill) -> SkillLoaded | NotAllowed | TurnOver:
        """Return the instructions of a skill, what it needs and which files it has."""
        skill = await self._find(request.agent_id, request.turn, request.name)
        if not isinstance(skill, Skill):
            return skill
        return SkillLoaded(
            instructions=skill.instructions,
            compatibility=skill.compatibility,
            programs=skill.programs,
            python_packages=skill.python_packages,
            files=tuple(
                SkillFile(path=path, size=len(content))
                for path, content in skill.files.items()
            ),
        )

    async def read_part(
        self, request: ReadSkillPart
    ) -> SkillPartRead | NotAllowed | TurnOver:
        """Return a part of a file of a skill."""
        skill = await self._find(request.agent_id, request.turn, request.name)
        if not isinstance(skill, Skill):
            return skill
        content = skill.files.get(request.path)
        if content is None or request.number > parts_of(len(content)):
            return NotAllowed(
                reason=f"The skill {request.name} has no file {request.path}."
            )
        begin = (request.number - 1) * FILE_PART
        return SkillPartRead(
            file=SkillFile(path=request.path, size=len(content)),
            content=content[begin : begin + FILE_PART],
        )

    async def _find(
        self, agent_id: UUID, turn: int, name: str
    ) -> Skill | NotAllowed | TurnOver:
        async with self._database.transaction() as data:
            agent = await data.agents.lock(agent_id)
            if not has_turn(agent, turn):
                return TurnOver()
            project = await data.projects.of_run(agent.run_id)
        for one in skills_for(self._catalog, agent, project):
            if one.name == name:
                return one
        return NotAllowed(reason=f"There is no skill {name} that you can use.")
