"""What the HTTP API sends about the skills."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel


class Skill(BaseModel):
    """A skill that the server read when it started."""

    name: str
    # What it does and when it is of use.
    description: str
    # What it says itself about where it works. Nothing acts on it.
    compatibility: str | None
    # What its programs need in the image for commands.
    programs: list[str]
    python_packages: list[str]
    # How many files it has and how many bytes these have together.
    files: int
    size: int
    # The agent types that allow it. A project can still leave it out.
    types: list[str]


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
