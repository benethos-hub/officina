"""The requests of a worker for the files of a project.

A file is larger than one message, so it travels in parts, one request for each.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Final, Literal, Self
from uuid import UUID

from pydantic import Field, TypeAdapter, model_validator

from benethos_officina_common.messages import Message, Refused, TurnOver
from benethos_officina_common.messaging.events import Count, Number
from benethos_officina_common.messaging.links import ProjectLinks
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.texts import BoundedText, FileName, FolderNames, Name

# So many files go along with one text of a person.
MAX_FILES_OF_TEXT: Final = 10
# In bytes.
MAX_FILE: Final = 20_000_000
# NATS carries messages of up to 1 MiB. A part travels as base64, which is a third
# longer.
FILE_PART: Final = 500_000

FileSize = Annotated[int, Field(ge=0, le=MAX_FILE)]
# Where a file lies in the repository, from its top and with "/" between the parts. The
# end of a very long path is cut off. So it is there to be read, and it opens nothing.
PathOfCopy = Annotated[Name, Field(min_length=1)]


class FileSide(StrEnum):
    """Where a file of a project belongs, with all its versions."""

    # A person gave it to the project, or the coordinator put it there when a person
    # asked for it. No other agent changes it.
    ATTACHMENTS = "attachments"
    # An agent saved it.
    RESULTS = "results"


class FileGroup(StrEnum):
    """What a file is for the person who looks for it."""

    PICTURE = "picture"
    # A Word document, a PDF or slides.
    DOCUMENT = "document"
    # An Excel table, or values in lines of text.
    TABLE = "table"
    # Any other text, such as Markdown, JSON or a program.
    TEXT = "text"
    # An archive, and what has an ending that nobody knows.
    OTHER = "other"


# Files with these endings are plain text, such as programs and their settings.
_PLAIN: Final = (
    *("txt", "log", "rst", "tex", "tsv", "jsonl", "xml", "sql", "diff", "patch"),
    *("ini", "cfg", "conf", "toml", "yaml", "yml", "sh", "bat", "ps1"),
    *("py", "js", "ts", "jsx", "tsx", "css", "java", "kt", "go", "rs", "rb", "php"),
    *("c", "h", "cpp", "hpp", "cs"),
)
# The machine that asks can know other kinds. These are the same everywhere.
_KINDS: Final = dict.fromkeys(_PLAIN, "text/plain") | {
    "md": "text/markdown",
    "csv": "text/csv",
    "html": "text/html",
    "json": "application/json",
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "svg": "image/svg+xml",
    "zip": "application/zip",
}


def kind_of(name: str) -> str:
    """Return the kind of a file, which its ending says. Nobody looked inside."""
    return _KINDS.get(_ending_of(name), "application/octet-stream")


def file_in_words(name: str, size: int) -> str:
    """Return the name of a file with its kind and its size, for a model."""
    return f"{name} ({kind_of(name)}, {_size_in_words(size)})"


def _size_in_words(size: int) -> str:
    if size < 1_000:
        return f"{size} bytes"
    if size < 1_000_000:
        return f"{size / 1_000:.0f} kB"
    return f"{size / 1_000_000:.1f} MB"


# These know more endings than the kinds. A person gives files that nothing here reads.
_GROUPS: Final = (
    dict.fromkeys(
        ("docx", "pdf", "pptx", "doc", "odt", "rtf", "ppt", "odp"), FileGroup.DOCUMENT
    )
    | dict.fromkeys(("xlsx", "csv", "tsv", "xls", "ods"), FileGroup.TABLE)
    | dict.fromkeys(("heic", "heif", "tif", "tiff", "bmp", "avif"), FileGroup.PICTURE)
)


def group_of(name: str) -> FileGroup:
    """Return the group of a file, which its ending says as well."""
    ending, kind = _ending_of(name), kind_of(name)
    if ending in _GROUPS:
        return _GROUPS[ending]
    if kind.startswith("image/"):
        return FileGroup.PICTURE
    if kind.startswith("text/") or kind == "application/json":
        return FileGroup.TEXT
    return FileGroup.OTHER


def _ending_of(name: str) -> str:
    """Return the ending in small letters and without its dot, or an empty text."""
    _, dot, ending = name.rpartition(".")
    return ending.lower() if dot else ""


# Files of these kinds are no text, so nobody can write one as a text.
_NO_TEXT: Final = frozenset(
    {"pdf", "docx", "xlsx", "pptx", "png", "jpg", "jpeg", "gif", "webp", "zip"}
)


def can_be_text(name: str) -> bool:
    """Say whether a text can be a file of the kind that its ending says."""
    return _ending_of(name) not in _NO_TEXT


def is_picture(name: str) -> bool:
    """Say whether a model can be shown a file as a picture, as its ending says."""
    # An SVG is a text that draws one.
    return group_of(name) == FileGroup.PICTURE and _ending_of(name) != "svg"


def parts_of(size: int) -> int:
    """Return in how many parts a file travels. An empty one has a part too."""
    return max(1, -(-size // FILE_PART))


class ProjectFile(Message):
    """One version of a file of a project."""

    name: FileName
    version: Number
    size: FileSize
    # The same for every version of a name.
    belongs_to: FileSide
    saved_at: datetime
    # The title of the thread whose run saved it. Without one a person did.
    thread: BoundedText | None
    # The thread is the console of the project then.
    by_coordinator: bool
    # The file in the repository, when an agent saved a copy of it. Neither follows the
    # other.
    copy_of: PathOfCopy | None


class FileOfTask(Message):
    """A file that came with the task of an agent. The task names it too."""

    name: FileName
    version: Number


class _FileOfAgent(Message):
    """What a worker says about a file that an agent saves."""

    agent_id: UUID
    turn: Number
    name: FileName
    # Of the whole file.
    size: FileSize
    # Whether it lay in the workplace of the agent. Otherwise the agent gave the text
    # itself, which cannot take the place of a copy.
    from_workplace: bool = False
    # The file in the repository, when this is a copy of one.
    copy_of: PathOfCopy | None = None


class SavePart(_FileOfAgent):
    """A worker hands over a part of a file that an agent saves.

    The parts of a file come in their order. With the last one the file is saved.
    """

    # The worker chooses it anew for each file that it saves.
    file_id: UUID
    number: Number
    content: bytes
    # The version that this one was made from. It has to be the newest one still. With 0
    # the project has no file of this name yet.
    made_from: Count | None = None
    # Whether the coordinator saves it among the attachments.
    as_attachment: bool = False

    @model_validator(mode="after")
    def _has_its_length(self) -> Self:
        before = (self.number - 1) * FILE_PART
        if self.number > parts_of(self.size):
            raise ValueError("the file has no such part")
        if len(self.content) != min(FILE_PART, self.size - before):
            raise ValueError("the part has another length")
        return self


class PartKept(Message):
    outcome: Literal["kept"] = "kept"


class ReportFile(_FileOfAgent):
    """A worker saved a file on the disk with the files of a project."""

    # The disk says which one it is. A report that comes again changes nothing.
    version: Number


class FileSaved(Message):
    """The file is whole now."""

    outcome: Literal["saved"] = "saved"
    version: Number


class Outdated(Message):
    """The file is not saved. The version that it was made from is not the newest."""

    outcome: Literal["outdated"] = "outdated"


class ListFiles(Message):
    """A worker asks what the project of an agent has beside its repository.

    It asks anew each time an agent needs it, since a person can change all of it.
    """

    agent_id: UUID
    turn: Number
    # Without them the answer has the links and the folders alone.
    with_files: bool = True
    # With one the answer has this file alone, or none, and neither links nor folders.
    name: FileName | None = None


class RemovedResult(Message):
    """A result that a person removed and that is still kept."""

    name: FileName
    # The newest version that was removed.
    version: Number


class FilesListed(Message):
    """The newest version of each file, the one saved last first, on each side."""

    outcome: Literal["listed"] = "listed"
    files: tuple[ProjectFile, ...]
    # How many more there are of each side.
    attachments_left_out: Count = 0
    results_left_out: Count = 0
    # For a project with its files on a disk alone. The disk still has them.
    removed: tuple[RemovedResult, ...] = ()
    # The pages of the project that its agents read by name.
    links: ProjectLinks = ()
    # The folders that its agents read, by name. They lie below one that the worker was
    # started with. A coordinator reads none of the two.
    folders: FolderNames = ()


class ReadPart(Message):
    """A worker asks for a part of a file."""

    agent_id: UUID
    turn: Number
    name: FileName
    # Without one it is the newest.
    version: Number | None
    number: Number


class PartRead(Message):
    outcome: Literal["read"] = "read"
    file: ProjectFile
    content: bytes


SaveAnswer = Annotated[
    PartKept | FileSaved | Outdated | NotAllowed | TurnOver | Refused,
    Field(discriminator="outcome"),
]
SAVE_ANSWER: TypeAdapter[SaveAnswer] = TypeAdapter(SaveAnswer)
ListAnswer = Annotated[
    FilesListed | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
ReportAnswer = Annotated[
    FileSaved | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
REPORT_ANSWER: TypeAdapter[ReportAnswer] = TypeAdapter(ReportAnswer)
LIST_ANSWER: TypeAdapter[ListAnswer] = TypeAdapter(ListAnswer)
ReadAnswer = Annotated[
    PartRead | NotAllowed | TurnOver | Refused, Field(discriminator="outcome")
]
READ_ANSWER: TypeAdapter[ReadAnswer] = TypeAdapter(ReadAnswer)
