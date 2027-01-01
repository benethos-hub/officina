"""What the HTTP API sends about the server itself and about its workers."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.skills import AllowedSkills
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messaging.console import MemoryMode, Mode
from benethos_officina_common.messaging.turns import Instructions
from benethos_officina_common.projects import ArchiveSize, PartOfTask, ThreadsAtWork
from benethos_officina_common.states import Ability
from benethos_officina_common.texts import GivenId, LanguageName
from benethos_officina_common.users import NamedUser


class ProjectDefaults(BaseModel):
    """The values with which the form of a new project begins.

    They mean what they mean in a project. The server gives them to no project by
    itself, and one that exists keeps its own.
    """

    model_config = ConfigDict(extra="forbid")

    results: Mode = Mode.AUTO
    questions: Mode = Mode.AUTO
    memory: MemoryMode = MemoryMode.AUTO
    pinned_size: PartOfTask = 4_000
    thread_points_size: PartOfTask = 2_000
    directory_size: PartOfTask = 2_000
    archive_size: ArchiveSize = 10_000_000
    skills: AllowedSkills = "all"
    coordinator_model: GivenId | None = None
    notices: bool = True
    threads_at_work: ThreadsAtWork = 3
    lasting_branches: bool = False


class SettingsForAll(BaseModel):
    """What a person sets for all projects. Empty texts reach no agent."""

    model_config = ConfigDict(extra="forbid")

    # Every agent gets them, in front of the instructions of its project.
    writing_rules: Instructions = ""
    # The agents that a person talks to answer in it.
    answer_language: LanguageName = ""
    new_project: ProjectDefaults = ProjectDefaults()


class KeptSettings(SettingsForAll):
    """The settings for all projects, with who changed them last."""

    # Both are missing before somebody did.
    by_user: NamedUser | None
    changed_at: datetime | None


class SharedPart(BaseModel):
    """A text that agents of several types get behind the one of their type."""

    name: str
    # One sentence for a reader.
    description: str
    instructions: str
    # The types whose agents get it.
    types: list[str]
    # Whether their project has to have a repository or has to have none. Missing when
    # that makes no difference.
    repository: bool | None


class Configuration(BaseModel):
    """What the server read from its files when it started."""

    agent_types: list[AgentType]
    # In the order in which an agent gets them.
    parts: list[SharedPart]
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
