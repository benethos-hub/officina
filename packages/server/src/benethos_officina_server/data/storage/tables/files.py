"""The tables of the files."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Table,
    Text,
    Uuid,
    text,
)

from benethos_officina_common.messaging.files import FileSide
from benethos_officina_common.states import Author
from benethos_officina_server.data.storage.tables.columns import one_of, set_by_clock
from benethos_officina_server.data.storage.tables.metadata import metadata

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
    # When the file was removed, and one id for all versions that went together. They
    # are missing on a file that is there.
    Column("removed_at", DateTime(timezone=True)),
    Column("removal_id", Uuid, key="removal"),
    # Whether a person or the coordinator removed it, and the user.
    one_of("removed_by", Author),
    Column("removed_by_user_id", Uuid),
    CheckConstraint(
        "(removed_at IS NULL) = (removal_id IS NULL)", name="removed_together"
    ),
    # A name that was removed is free for another file.
    Index(
        "files_version_key",
        "project_id",
        "name",
        "version",
        unique=True,
        postgresql_where=text("removed_at IS NULL"),
    ),
    Index(
        "files_chat_version_key",
        "chat_id",
        "name",
        "version",
        unique=True,
        postgresql_where=text("chat_id IS NOT NULL"),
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
    Column("run_id", Uuid, ForeignKey("runs.id"), nullable=False, index=True),
    Column("place", BigInteger, nullable=False),
    # The name that the text knows it by, when it has another one now.
    Column("named_before", Text),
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
