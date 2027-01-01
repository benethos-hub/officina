"""The tables of the projects, and what holds for all of them."""

from __future__ import annotations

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
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from benethos_officina_server.data.storage.tables.metadata import metadata

projects = Table(
    "projects",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("instructions", Text, nullable=False),
    # The name of a folder that every worker knows, and no path.
    Column("repository", Text),
    # Whether the system makes that folder.
    Column("makes_repository", Boolean, nullable=False),
    Column("start_branch", Text),
    # The address of the repository at a Git server.
    Column("remote", Text),
    # The product that runs there.
    Column("git_server", Text),
    # Whether each of its threads gets a branch with a lasting name.
    Column("lasting_branches", Boolean, nullable=False),
    # Whether a confirmed result moves the branch that threads start from.
    Column("moves_start", Boolean, nullable=False),
    # The type of the agent in its console and its model. Without them the server
    # and the type say it.
    Column("coordinator", Text),
    Column("coordinator_model", Text),
    # Whether its console gets notices.
    Column("notices", Boolean, nullable=False),
    # How many of its threads work side by side at most.
    Column("threads_at_work", BigInteger, nullable=False),
    # The paths that its coordinator reads, as a list.
    Column("papers", JSONB, nullable=False),
    # Who confirms a result, and who answers a question of a thread.
    Column("results", Text, nullable=False),
    Column("questions", Text, nullable=False),
    # Who decides what enters its memory.
    Column("memory", Text, nullable=False),
    # The most characters of the pinned entries, and of the points of a thread that
    # come with a task. Then the size at which its archives count as full, in bytes.
    Column("pinned_size", BigInteger, nullable=False),
    Column("thread_points_size", BigInteger, nullable=False),
    Column("directory_size", BigInteger, nullable=False),
    Column("archive_size", BigInteger, nullable=False),
    # Where its files lie: at the server or on a disk.
    Column("files_at", Text, nullable=False),
    Column("folders", JSONB, nullable=False),
    Column("links", JSONB, nullable=False),
    # The names of the skills that it allows, or one text for all of them.
    Column("skills", JSONB, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    # An archived project takes no task, and its name is free.
    Column("archived_at", DateTime(timezone=True)),
    Index(
        "projects_name",
        "name",
        unique=True,
        postgresql_where=text("archived_at IS NULL"),
    ),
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
    Column("by_id", Uuid),
    Column("changed_at", DateTime(timezone=True)),
    CheckConstraint("is_only", name="settings_for_all_only"),
)


credentials = Table(
    "credentials",
    metadata,
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="credentials_project"),
        primary_key=True,
    ),
    # What signs in at the remote, encrypted. The key is not in the database.
    Column("sealed", LargeBinary, nullable=False),
    # Who set it.
    Column("by_id", Uuid),
)


# What persons did with the projects themselves. It names what changed and no value.
project_changes = Table(
    "project_changes",
    metadata,
    Column("number", BigInteger, Identity(always=True), primary_key=True),
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="project_changes_project"),
        nullable=False,
    ),
    Column(
        "time",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    ),
    Column("by_id", Uuid),
    Column("what", Text, nullable=False),
    # The names of what it was done with, such as fields, a link or a file, as a list.
    Column("about", JSONB, nullable=False),
    Index("project_changes_of_project", "project_id", "number"),
)


repository_packs = Table(
    "repository_packs",
    metadata,
    # A pack that is handed to the workers once more gets another one.
    Column("id", Uuid, primary_key=True),
    # A new pack takes the place of the one before.
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="repository_packs_project"),
        nullable=False,
        unique=True,
    ),
    Column("state", Text, nullable=False),
    Column("attempt", BigInteger, nullable=False),
    Column(
        "asked_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column(
        "changed_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("published_at", DateTime(timezone=True)),
    # What was packed. These are missing until the first part is there.
    Column("commit", Text),
    Column("committed_at", DateTime(timezone=True)),
    Column("branch", Text),
    Column("size", BigInteger),
    Column("left_out", JSONB, nullable=False),
    Column("more_left_out", BigInteger, nullable=False),
    Column("reason", Text),
)


repository_pack_parts = Table(
    "repository_pack_parts",
    metadata,
    Column(
        "pack_id",
        Uuid,
        ForeignKey(
            "repository_packs.id",
            name="repository_pack_parts_pack",
            ondelete="CASCADE",
        ),
        primary_key=True,
    ),
    Column("number", BigInteger, primary_key=True, autoincrement=False),
    Column("content", LargeBinary, nullable=False),
)
