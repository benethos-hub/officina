"""The tables of the files. They belong to those in ``tables``."""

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
    func,
    text,
)

from benethos_officina_server.data.storage.tables import metadata

files = Table(
    "files",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id",
        Uuid,
        ForeignKey("projects.id", name="files_project"),
    ),
    # The chat to which it belongs. A file without a project and without a chat waits
    # for the text of a person.
    Column("chat_id", Uuid, ForeignKey("threads.id", name="files_chat")),
    Column("name", Text, nullable=False),
    # Among the attachments or the results. The same for every version of a name.
    Column("belongs_to", Text, nullable=False),
    # Missing until all parts are there.
    Column("version", BigInteger),
    Column("size", BigInteger, nullable=False),
    # The run whose agent saved it. Without one a person did.
    Column("run_id", Uuid, ForeignKey("runs.id", name="files_run")),
    # The path in the repository of what an agent copied from there.
    Column("copy_of", Text),
    # The user who saved it, or who sent it for a text.
    Column("by_id", Uuid),
    # Until all parts are there it says when the first one came.
    Column(
        "saved_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    # When the file was removed, and one id for all versions that went together. They
    # are missing on a file that is there.
    Column("removed_at", DateTime(timezone=True)),
    Column("removal", Uuid),
    # Whether a person or the coordinator removed it, and the user.
    Column("removed_by", Text),
    Column("removed_by_id", Uuid),
    CheckConstraint(
        "(removed_at IS NULL) = (removal IS NULL)", name="files_removed_together"
    ),
    # A name that was removed is free for another file.
    Index(
        "files_version",
        "project_id",
        "name",
        "version",
        unique=True,
        postgresql_where=text("removed_at IS NULL"),
    ),
    Index(
        "files_version_in_chat",
        "chat_id",
        "name",
        "version",
        unique=True,
        postgresql_where=text("chat_id IS NOT NULL"),
    ),
    CheckConstraint("project_id IS NULL OR chat_id IS NULL", name="files_in_one_place"),
)

# The files that went along with the text of a person, which is the task of a run.
files_of_texts = Table(
    "files_of_texts",
    metadata,
    Column(
        "file_id",
        Uuid,
        ForeignKey("files.id", name="files_of_texts_file", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "run_id",
        Uuid,
        ForeignKey("runs.id", name="files_of_texts_run"),
        nullable=False,
        index=True,
    ),
    Column("place", BigInteger, nullable=False),
    # The name that the text knows it by, when it has another one now.
    Column("named_before", Text),
)

file_parts = Table(
    "file_parts",
    metadata,
    Column(
        "file_id",
        Uuid,
        ForeignKey("files.id", name="file_parts_file", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("number", BigInteger, primary_key=True, autoincrement=False),
    Column("content", LargeBinary, nullable=False),
)
