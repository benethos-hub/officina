"""What the HTTP API takes and sends about a project."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from benethos_officina_common.descriptions.skills import AllowedSkills
from benethos_officina_common.messaging.console import MemoryMode, Mode, Papers
from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.messaging.links import ProjectLink, ProjectLinks
from benethos_officina_common.messaging.packs import (
    KindOfState,
    WhatIsLeftOut,
    refuse_no_state,
)
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.messaging.turns import Instructions
from benethos_officina_common.states import FilePlace, PackState, ProjectAct
from benethos_officina_common.texts import (
    AnyBranch,
    BoundedText,
    BranchName,
    CredentialSecret,
    CredentialUser,
    FileName,
    FolderName,
    FolderNames,
    GivenId,
    PlainName,
    RemoteAddress,
    RepositoryName,
)
from benethos_officina_common.users import NamedUser

# Each one needs a worker.
ThreadsAtWork = Annotated[int, Field(ge=1, le=20)]


# In characters. Every agent pays for them with each of its requests.
PartOfTask = Annotated[int, Field(ge=0, le=20_000)]
# In bytes.
ArchiveSize = Annotated[int, Field(ge=1_000_000, le=1_000_000_000)]


class Project(BaseModel):
    """Threads that belong together, and what holds for all of them."""

    id: UUID
    name: str
    description: str
    # Every agent of the project gets them, behind the instructions of its type.
    instructions: str
    # The name of the repository that its agents work on.
    repository: str | None
    # Whether the system makes that repository and chose its name.
    makes_repository: bool
    # The branch that its threads start from. Without one that is what is checked
    # out.
    start_branch: str | None
    # The address of the repository at a Git server.
    remote: str | None
    # The product that runs there. With it a confirmed result becomes a request to
    # merge.
    git_server: GitServer | None
    # Whether the server holds a credential for it. The API never shows one.
    has_credential: bool
    # Whether each of its threads gets a branch with a lasting name.
    lasting_branches: bool
    # Whether a confirmed result moves the branch that its threads start from. In a
    # repository that a person named it moves only while it is checked out nowhere.
    moves_start: bool
    # The type of the agent in its console. Without one the server takes its own
    # choice.
    coordinator: str | None
    # The logical name of the model of that agent, in place of the one of its type.
    coordinator_model: str | None
    # Whether the console hears of a thread that came to rest or asks something.
    notices: bool
    # How many of its threads work side by side at most.
    threads_at_work: int
    # What the coordinator reads in the repository: files, or folders with all that
    # is in them.
    papers: list[str]
    # Who confirms the result of a thread, and who answers its question.
    results: Mode
    questions: Mode
    # Who decides what enters its memory: a person every time, or its coordinator.
    memory: MemoryMode
    # How many characters its pinned entries may have together. They come with each
    # task.
    pinned_size: int
    # How many characters come with a task from the memory of its thread.
    thread_points_size: int
    # How many characters come with a task from the directory of its memory.
    directory_size: int
    # At how many bytes its archives count as full.
    archive_size: int
    # Where its files lie.
    files_at: FilePlace
    # The folders at the workers that its agents read.
    folders: list[str]
    # The pages that its agents read by name.
    links: list[ProjectLink]
    # The skills that its agents may use, as far as their types allow them.
    skills: Literal["all"] | list[str]
    created_at: datetime
    # An archived project can be read and takes no task. Its name is free for another.
    archived_at: datetime | None
    # Who set the credential for its remote.
    credential_by_user: NamedUser | None


class ProjectStep(BaseModel):
    """One thing that a person did with a project itself."""

    # It grows with every step.
    number: int
    time: datetime
    what: ProjectAct
    # The names of what it was done with, such as the fields that have another value
    # now, a link or a file. A value never stands here.
    about: list[str]
    # The name is missing once the user is removed. The whole is missing when nobody was
    # signed in.
    by_user: NamedUser | None


class NewProject(BaseModel):
    """What a person gives to enter a project."""

    model_config = ConfigDict(extra="forbid")

    name: PlainName
    description: BoundedText = ""
    instructions: Instructions = ""
    repository: RepositoryName | None = None
    # Asks for a repository that the system makes. Nothing else names one then.
    makes_repository: bool = False
    start_branch: BranchName | None = None
    remote: RemoteAddress | None = None
    git_server: GitServer | None = None
    lasting_branches: bool = False
    moves_start: bool = False
    coordinator: GivenId | None = None
    coordinator_model: GivenId | None = None
    notices: bool = True
    threads_at_work: ThreadsAtWork = 3
    papers: Papers = ()
    results: Mode = Mode.AUTO
    questions: Mode = Mode.AUTO
    memory: MemoryMode = MemoryMode.AUTO
    pinned_size: PartOfTask = 4_000
    thread_points_size: PartOfTask = 2_000
    directory_size: PartOfTask = 2_000
    archive_size: ArchiveSize = 10_000_000
    files_at: FilePlace = FilePlace.SERVER
    folders: FolderNames = ()
    links: ProjectLinks = ()
    skills: AllowedSkills = "all"

    @model_validator(mode="after")
    def _names_no_other_repository(self) -> Self:
        named = (self.repository, self.start_branch, self.remote)
        if self.makes_repository and any(one is not None for one in named):
            raise ValueError(
                "a repository that the system makes takes no name, no branch to start"
                " from and no remote"
            )
        return self


class ProjectChange(BaseModel):
    """What a person changes in a project. A field that is left out stays.

    A folder and a link are added and removed one by one, each with its own request. A
    whole list would undo what somebody else changed meanwhile.
    """

    model_config = ConfigDict(extra="forbid")

    description: BoundedText = ""
    instructions: Instructions = ""
    start_branch: BranchName | None = None
    remote: RemoteAddress | None = None
    # It goes with the remote, and with its address unless it is given again.
    git_server: GitServer | None = None
    lasting_branches: bool = False
    moves_start: bool = False
    coordinator: GivenId | None = None
    coordinator_model: GivenId | None = None
    notices: bool = True
    threads_at_work: ThreadsAtWork = 3
    papers: Papers = ()
    results: Mode = Mode.AUTO
    questions: Mode = Mode.AUTO
    memory: MemoryMode = MemoryMode.AUTO
    pinned_size: PartOfTask = 4_000
    thread_points_size: PartOfTask = 2_000
    directory_size: PartOfTask = 2_000
    archive_size: ArchiveSize = 10_000_000
    files_at: FilePlace = FilePlace.SERVER
    skills: AllowedSkills = "all"


class ProjectFolder(BaseModel):
    """A folder at the workers that the agents of a project read."""

    model_config = ConfigDict(extra="forbid")

    name: FolderName


class FileReturn(BaseModel):
    """What a person gives to bring a removed file back."""

    model_config = ConfigDict(extra="forbid")

    # Needed when another file has its name by now. Its versions all get it.
    name: FileName | None = None


class ProjectReturn(BaseModel):
    """What a person gives to take a project out of the archive."""

    model_config = ConfigDict(extra="forbid")

    # Needed when another project has its name by now.
    name: PlainName | None = None


class ProjectFile(BaseModel):
    """One version of a file of a project."""

    name: str
    # The first version of a name is 1.
    version: int
    # In bytes.
    size: int
    # The media type that the ending of the name stands for. Nobody looked inside.
    kind: str
    # The same for every version of a name.
    belongs_to: FileSide
    saved_at: datetime
    # The run whose agent saved it, with its thread and the title of that. Without
    # them a person did.
    run_id: UUID | None
    thread_id: UUID | None
    thread: str | None
    # The thread is the console of the project then, and the run is one of it.
    by_coordinator: bool
    # The path in the repository when an agent saved a file of its working copy. Neither
    # follows the other.
    copy_of: str | None
    # The user who saved it, when a person did.
    by_user: NamedUser | None


class LeftOut(BaseModel):
    """An entry of a repository that is not in the pack of it."""

    path: str
    # A repository inside of this one, a link that leads out of it, or a name that is
    # not safe to unpack.
    what: WhatIsLeftOut


class WantedState(BaseModel):
    """The state of a repository that a person chooses."""

    model_config = ConfigDict(extra="forbid")

    kind: KindOfState
    # Of a commit it is the hash, or at least the first 7 characters of it.
    name: AnyBranch

    @model_validator(mode="after")
    def _names_a_state(self) -> Self:
        refuse_no_state(self.kind, self.name)
        return self


class NamedState(BaseModel):
    """A branch or a tag of a repository, and the commit that it named."""

    name: str
    commit: str


class StatesToChoose(BaseModel):
    """The branches and the tags of a repository, the newest first."""

    branches: list[NamedState]
    # How many more there are.
    more_branches: int
    tags: list[NamedState]
    more_tags: int
    # When a worker named them. They do not follow the repository.
    told_at: datetime


class RepositoryPack(BaseModel):
    """The files of one commit of the repository of a project, packed for a person."""

    state: PackState
    asked_at: datetime
    # When the state changed, or a worker was heard last.
    changed_at: datetime
    # What a person chose. Without it that is where a new thread would start.
    wanted: WantedState | None
    # What can be chosen. Missing until a worker has named it.
    states: StatesToChoose | None
    # What is in it. With a remote it is what was fetched from there last. These are
    # missing until it is ready.
    commit: str | None
    committed_at: datetime | None
    # Missing too when no branch was checked out, and when a tag or a commit was chosen.
    branch: str | None
    # In bytes.
    size: int | None
    left_out: list[LeftOut]
    # How many more there are.
    more_left_out: int
    # Why there is none, in words for a person.
    reason: str | None
    # When it is deleted. Missing until it is ready.
    gone_at: datetime | None


class RepositoryFile(BaseModel):
    """A file in a folder of a packed repository."""

    # Without the folder.
    name: str
    # The media type that the ending of the name stands for. Nobody looked inside.
    kind: str
    # In bytes.
    size: int
    # It holds only the path that it leads to, and nothing hands it out.
    link: bool


class RepositoryFolder(BaseModel):
    """What lies right in a folder of a packed repository."""

    # What was packed.
    commit: str
    committed_at: datetime
    # Missing when no branch was checked out, and when a tag or a commit was chosen.
    branch: str | None
    # From the top, with "/" between the parts. It is empty for the top itself.
    path: str
    # Their names, without what lies in them.
    folders: list[str]
    files: list[RepositoryFile]
    # How many entries are not named. The folders are named first.
    more: int


class NewCredential(BaseModel):
    """What a person gives so that workers can sign in at the remote of a project."""

    model_config = ConfigDict(extra="forbid")

    # Many Git servers take any name beside a token.
    user: CredentialUser = "officina"
    secret: CredentialSecret
