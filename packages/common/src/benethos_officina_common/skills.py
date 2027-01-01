"""What the HTTP API sends about the skills."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class UnmetNeeds(BaseModel):
    """What the image of the sandbox did not hold when an agent loaded a skill."""

    programs: list[str]
    python_packages: list[str]


class SkillLoad(BaseModel):
    """How it went when an agent loaded a skill."""

    time: datetime
    run_id: UUID
    agent_id: UUID
    # Whether the agent got the instructions.
    loaded: bool
    # Missing when nobody looked, as for an agent that runs no commands.
    missing: UnmetNeeds | None


class Skill(BaseModel):
    """A skill that the server read when it started."""

    name: str
    # What it does and when it is of use.
    description: str
    # What it says itself about where it works. Nothing acts on it.
    compatibility: str | None
    # What its programs need in the image of the sandbox.
    programs: list[str]
    python_packages: list[str]
    # How many files it has and how many bytes these have together.
    files: int
    size: int
    # The types whose agents can use it. A project can still leave it out.
    types: list[str]
    # Missing when no agent has loaded it yet.
    newest_load: SkillLoad | None


class RefusedSkill(BaseModel):
    """A folder that holds no skill which can be used."""

    folder: str
    reason: str


class MissingSkill(BaseModel):
    """A name for which there is no skill. A type or a project names it."""

    name: str
    type: str | None
    project_id: UUID | None
    project: str | None


class SkillList(BaseModel):
    skills: list[Skill]
    refused: list[RefusedSkill]
    missing: list[MissingSkill]
