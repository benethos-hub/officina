"""The tables of the files."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    LargeBinary,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author
from benethos_officina_server.data.storage.tables.columns import one_of, set_by_clock
from benethos_officina_server.data.storage.tables.metadata import metadata

# The removals of files. All versions of a name go with one, and they come back or are
# deleted together.
file_removals = Table(
    "file_removals",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("project_id", Uuid, ForeignKey("projects.id"), nullable=False),
    set_by_clock("removed_at"),
    # Whether a person or the coordinator did it, and the user.
    one_of("removed_by", Author, nullable=False),
    Column("removed_by_user_id", Uuid),
    CheckConstraint(
        "(removed_by = 'person') = (removed_by_user_id IS NOT NULL)", name="user"
    ),
    Index(None, "project_id", "removed_at"),
)


files = Table(
    "files",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("project_id", Uuid, ForeignKey("projects.id")),
    # The chat to which it belongs. A file without a project and without a chat waits
    # for the text of a person.
    Column("chat_id", Uuid, ForeignKey("threads.id")),
    Column("name", Text, nullable=False),
    # Among the attachments or the results. The same for every version of a name.
    one_of("belongs_to", FileSide, nullable=False),
    # Missing until all parts are there.
    Column("version", BigInteger),
    Column("size", BigInteger, nullable=False),
    # The run whose agent saved it. Without one a person did.
    Column("run_id", Uuid, ForeignKey("runs.id")),
    # The path in the repository of what an agent copied from there.
    Column("copy_of", Text),
    # The user who saved it, or who sent it for a text.
    Column("saved_by_user_id", Uuid, key="by_id"),
    # Until all parts are there it says when the first one came.
    set_by_clock("saved_at"),
    # The removal that it went with. Missing on a file that is there.
    Column(
        "removal_id",
        Uuid,
        ForeignKey("file_removals.id", ondelete="CASCADE"),
        key="removal",
    ),
    # A name that was removed is free for another file.
    Index(
        "files_version_key",
        "project_id",
        "name",
        "version",
        unique=True,
        postgresql_where=text("removal_id IS NULL"),
    ),
    # A file of a chat has one version.
    Index(
        "files_chat_name_key",
        "chat_id",
        "name",
        unique=True,
        postgresql_where=text("chat_id IS NOT NULL"),
    ),
    # All that a project keeps, with the removed files.
    Index(None, "project_id"),
    Index(None, "run_id"),
    Index(None, "removal"),
    # The files of a user that wait for a text.
    Index(
        "files_waiting_idx",
        "by_id",
        postgresql_where=text("project_id IS NULL AND chat_id IS NULL"),
    ),
    # It lies in a project, or in a chat as a whole file, or it waits for the text of
    # its user.
    CheckConstraint(
        "CASE WHEN project_id IS NOT NULL THEN chat_id IS NULL"
        " WHEN chat_id IS NOT NULL THEN version IS NOT NULL AND removal_id IS NULL"
        " ELSE saved_by_user_id IS NOT NULL AND version IS NULL"
        " AND removal_id IS NULL END",
        name="place",
    ),
    # Either an agent saved it or a person did.
    CheckConstraint("num_nonnulls(run_id, saved_by_user_id) = 1", name="author"),
)


# The files that went along with the text of a person, which is the task of a run.
given_files = Table(
    "given_files",
    metadata,
    Column(
        "file_id", Uuid, ForeignKey("files.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("run_id", Uuid, ForeignKey("runs.id"), nullable=False),
    Column("place", BigInteger, nullable=False),
    # The name that the text knows it by, when it has another one now.
    Column("named_before", Text),
    UniqueConstraint("run_id", "place"),
)


file_parts = Table(
    "file_parts",
    metadata,
    Column(
        "file_id", Uuid, ForeignKey("files.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("number", BigInteger, primary_key=True, autoincrement=False),
    Column("content", LargeBinary, nullable=False),
)
