"""The tables of the projects, and what holds for all of them."""

from __future__ import annotations

from typing import Final, get_args

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Table,
    Text,
    Uuid,
    column,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from benethos_officina_common.messaging.console import MemoryMode, Mode
from benethos_officina_common.messaging.packs import KindOfState
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.states import PackState, ProjectAct
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.tables.columns import (
    is_among,
    one_of,
    set_by_clock,
)
from benethos_officina_server.data.storage.tables.metadata import metadata

# What a person does with a project that another user gets or loses.
_ABOUT_A_USER: Final = (
    ProjectAct.HANDED_OVER,
    ProjectAct.SHARED,
    ProjectAct.ACCESS_CHANGED,
    ProjectAct.SHARE_ENDED,
)

projects = Table(
    "projects",
    metadata,
    Column("id", Uuid, primary_key=True),
    # A user who owns a project cannot be removed.
    Column(
        "owner_user_id", Uuid, ForeignKey("users.id"), nullable=False, key="owner_id"
    ),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("instructions", Text, nullable=False),
    # The name of a folder that a worker makes, and no path.
    Column("repository", Text),
    # Whether the system began it empty. One with a remote is a clone.
    Column("makes_repository", Boolean, nullable=False),
    Column("start_branch", Text),
    # The address of the repository at a Git server.
    Column("remote", Text),
    # The product that runs there.
    one_of("git_server", GitServer),
    # Whether each of its threads gets a branch with a lasting name.
    Column("lasting_branches", Boolean, nullable=False),
    # The type of the agent in its console and its model. Without them the server
    # and the type say it.
    Column("coordinator", Text),
    Column("coordinator_model", Text),
    # Whether its console gets notices.
    Column("gets_notices", Boolean, nullable=False, key="notices"),
    # How many of its threads work side by side at most.
    Column("threads_at_work", BigInteger, nullable=False),
    # The paths that its coordinator reads.
    Column("papers", ARRAY(Text), nullable=False),
    # Who confirms a result, and who answers a question of a thread.
    one_of("results_mode", Mode, nullable=False, key="results"),
    one_of("questions_mode", Mode, nullable=False, key="questions"),
    # Who decides what enters its memory.
    one_of("memory_mode", MemoryMode, nullable=False, key="memory"),
    # The most characters of the pinned entries, and of the points of a thread that
    # come with a task. Then the size at which its archives count as full, in bytes.
    Column("pinned_size", BigInteger, nullable=False),
    Column("thread_points_size", BigInteger, nullable=False),
    Column("directory_size", BigInteger, nullable=False),
    Column("archive_size", BigInteger, nullable=False),
    Column("links", JSONB, nullable=False),
    # The names of the skills that it allows. Missing when it allows all.
    Column("skills", ARRAY(Text)),
    set_by_clock("created_at"),
    # An archived project takes no task, and its name is free.
    Column("archived_at", DateTime(timezone=True)),
    # An empty repository is no clone of a remote.
    CheckConstraint(
        "NOT makes_repository OR (repository IS NOT NULL AND remote IS NULL)",
        name="made_repository",
    ),
    CheckConstraint("remote IS NULL OR repository IS NOT NULL", name="remote"),
    CheckConstraint(
        "git_server IS NULL OR remote IS NOT NULL", name="git_server_of_remote"
    ),
    # Two users can give their projects the same name.
    Index(
        "projects_name_key",
        "owner_id",
        "name",
        unique=True,
        postgresql_where=text("archived_at IS NULL"),
    ),
    Index(None, "owner_id"),
)


# The users whom the owner of a project let in. The owner has no row.
project_members = Table(
    "project_members",
    metadata,
    Column("project_id", Uuid, ForeignKey("projects.id"), primary_key=True),
    Column(
        "user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    ),
    one_of("access", Access, nullable=False),
    set_by_clock("shared_at"),
    Index(None, "user_id"),
)


# What a person sets for all projects. It has one row at most.
settings_for_all = Table(
    "settings_for_all",
    metadata,
    Column("is_only", Boolean, primary_key=True),
    Column("writing_rules", Text, nullable=False),
    Column("answer_language", Text, nullable=False),
    # The values with which the form of a new project begins.
    Column("new_project", JSONB, nullable=False),
    # Who changed them last, and when.
    Column("changed_by_user_id", Uuid),
    Column("changed_at", DateTime(timezone=True)),
    CheckConstraint("is_only", name="only"),
)


project_credentials = Table(
    "project_credentials",
    metadata,
    Column("project_id", Uuid, ForeignKey("projects.id"), primary_key=True),
    # What signs in at the remote, encrypted. The key is not in the database.
    Column("sealed", LargeBinary, nullable=False),
    # Who set it.
    Column("set_by_user_id", Uuid, nullable=False),
)


# What persons did with the projects themselves. It names what changed and no value.
project_changes = Table(
    "project_changes",
    metadata,
    Column(
        "position", BigInteger, Identity(always=True), primary_key=True, key="number"
    ),
    Column("project_id", Uuid, ForeignKey("projects.id"), nullable=False),
    set_by_clock("happened_at", key="time"),
    Column("by_user_id", Uuid, nullable=False),
    one_of("what", ProjectAct, nullable=False),
    # The names of what it was done with, such as fields, a link or a file.
    Column("about", ARRAY(Text), nullable=False),
    # The user who got the project, or whose access it is about.
    Column("about_user_id", Uuid),
    CheckConstraint(
        column("about_user_id").is_not(None) == is_among("what", _ABOUT_A_USER),
        name="about_user",
    ),
    Index(None, "project_id", "number"),
)


repository_packs = Table(
    "repository_packs",
    metadata,
    # A pack that is handed to the workers once more gets another one.
    Column("id", Uuid, primary_key=True),
    # A new pack takes the place of the one before.
    Column("project_id", Uuid, ForeignKey("projects.id"), nullable=False, unique=True),
    one_of("state", PackState, nullable=False),
    Column("attempt", BigInteger, nullable=False),
    set_by_clock("asked_at"),
    set_by_clock("changed_at"),
    Column("published_at", DateTime(timezone=True)),
    # What a person chose. Without it that is where a new thread would start.
    one_of("wanted_kind", get_args(KindOfState)),
    Column("wanted_name", Text),
    # The branches and the tags, and when a worker named them. Both are missing until
    # the first worker that packs the repository has looked there.
    Column("states", JSONB(none_as_null=True)),
    Column("states_at", DateTime(timezone=True)),
    # What was packed. These are missing until the first part is there.
    Column("commit", Text),
    Column("committed_at", DateTime(timezone=True)),
    Column("branch", Text),
    Column("size", BigInteger),
    Column("left_out", JSONB, nullable=False),
    Column("more_left_out", BigInteger, nullable=False),
    # Why it failed.
    Column("reason", Text),
    CheckConstraint("(state = 'failed') = (reason IS NOT NULL)", name="failed"),
    CheckConstraint(
        "(wanted_kind IS NULL) = (wanted_name IS NULL)", name="wanted_state"
    ),
    CheckConstraint("(states IS NULL) = (states_at IS NULL)", name="named_states"),
)


repository_pack_parts = Table(
    "repository_pack_parts",
    metadata,
    Column(
        "pack_id",
        Uuid,
        ForeignKey("repository_packs.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("number", BigInteger, primary_key=True, autoincrement=False),
    Column("content", LargeBinary, nullable=False),
)
