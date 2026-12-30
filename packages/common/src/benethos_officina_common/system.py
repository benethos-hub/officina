"""What the HTTP API sends about the server itself and about its workers."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.states import Ability


class Configuration(BaseModel):
    """What the server read from its files when it started."""

    agent_types: list[AgentType]
    workflows: list[Workflow]
    checks: list[Check]


class SeenWorker(BaseModel):
    """A worker that sent a sign a short time ago."""

    # It gets a new one with every start.
    id: UUID
    # By the clock of the server.
    first_seen_at: datetime
    last_seen_at: datetime
    # The logical names of its models. Nobody has tried whether one answers.
    models: list[str]
    # All but a model. A repository or a folder means that it was started with a place
    # for them. It says nothing about a single one.
    can: list[Ability]


class NamedProject(BaseModel):
    id: UUID
    name: str


class Missing(BaseModel):
    """Something that no worker can do, and who needs it."""

    ability: Ability
    # The logical name of the model, or that of the repository or the folder.
    name: str | None
    types: list[str]
    projects: list[NamedProject]


class ServerState(BaseModel):
    started_at: datetime
    # The revision of the tables, and the one that this server was built for.
    database_revision: str | None
    newest_revision: str
    # Whether NATS answered this request.
    nats_answers: bool
    # How many tasks no worker has taken yet, and how many are at work. Missing when
    # NATS does not answer.
    tasks_waiting: int | None
    tasks_at_work: int | None
    # The one that was there first comes first.
    workers: list[SeenWorker]
    # Missing for a while after the start of the server, since a worker that it has not
    # heard yet can do more. When no worker is there, everything that is needed is here.
    missing: list[Missing] | None
