"""The skills of one agent in one turn. The server has them."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from pydantic import TypeAdapter, ValidationError
from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.tools.surroundings import Skills
from agent_xt_common.descriptions.skills import SkillPath
from agent_xt_common.messaging.files import parts_of
from agent_xt_common.messaging.skills import (
    LoadSkill,
    ReadSkillPart,
    SkillLoaded,
    SkillPartRead,
)
from agent_xt_common.messaging.tree import NotAllowed
from agent_xt_common.messaging.turns import Briefing

_PATH: TypeAdapter[str] = TypeAdapter(SkillPath)


class SkillServer(Protocol):
    """What the server is asked for skills. Each raises ``TurnOverError``."""

    async def load_skill(self, request: LoadSkill) -> SkillLoaded | NotAllowed: ...

    async def read_skill(
        self, request: ReadSkillPart
    ) -> SkillPartRead | NotAllowed: ...


def skills_for(
    briefing: Briefing, server: SkillServer, agent_id: UUID
) -> Skills | None:
    """Return the skills of an agent, or ``None`` when it may use none."""
    if not briefing.skills:
        return None
    return SkillsAtServer(server, agent_id, briefing)


class SkillsAtServer:
    """Loads skills from the server. Their files travel in parts."""

    def __init__(self, server: SkillServer, agent_id: UUID, briefing: Briefing) -> None:
        self._server = server
        self._agent_id = agent_id
        self._turn = briefing.turn
        self._names = {one.name for one in briefing.skills}
        # An agent reads a long file in pieces, one call after another.
        self._last: tuple[tuple[str, str], bytes] | None = None

    async def load(self, name: str) -> SkillLoaded:
        self._refuse_unknown(name)
        answer = await self._server.load_skill(
            LoadSkill(agent_id=self._agent_id, turn=self._turn, name=name)
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        return answer

    async def read(self, name: str, path: str) -> bytes:
        self._refuse_unknown(name)
        try:
            _PATH.validate_python(path)
        except ValidationError:
            raise ToolFailed(f"The skill {name} has no file {path}.") from None
        if self._last is not None and self._last[0] == (name, path):
            return self._last[1]
        first = await self._part(name, path, 1)
        parts = [first.content]
        for number in range(2, parts_of(first.file.size) + 1):
            parts.append((await self._part(name, path, number)).content)
        self._last = ((name, path), b"".join(parts))
        return self._last[1]

    async def _part(self, name: str, path: str, number: int) -> SkillPartRead:
        answer = await self._server.read_skill(
            ReadSkillPart(
                agent_id=self._agent_id,
                turn=self._turn,
                name=name,
                path=path,
                number=number,
            )
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        return answer

    def _refuse_unknown(self, name: str) -> None:
        # The server says the same. A name can also be none that it would take.
        if name not in self._names:
            raise ToolFailed(f"There is no skill {name} that you can use.")
