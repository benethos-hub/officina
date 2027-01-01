"""Texts of a bounded length, as the messages of Officina carry them.

A text comes from a model, a tool or a person and can hold anything. Two
things cannot travel. PostgreSQL stores no null character, and UTF-8 has
no form for a lone surrogate. Both are replaced before a text is sent and
refused when one arrives.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Annotated, TypeGuard

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    SecretStr,
    TypeAdapter,
    ValidationError,
)

MAX_TEXT = 16_000
# What a coordinator carries from its earlier runs, all together.
MAX_LONG_TEXT = 100_000
MAX_NAME = 200
MAX_NAMES = 100
# The branch of a thread holds the names of its project and of itself, each with an id.
MAX_BRANCH = 250
# The branches from below that the message on a closed copy names. In JSON the longest
# one has 388 bytes: 250 of its name, 64 of its commit, 36 of its origin, 37 of the
# keys and signs around them and a comma. 2,600 of them are 1,008,800 bytes. That
# leaves 39,776 of the 1,048,576 bytes of a message for the rest, which needs less than
# 5,000. The server for development sets no other size than that of NATS.
MAX_BRANCHES_LEFT = 2_600
MAX_PLAIN_NAME = 60
MAX_REPOSITORY_NAME = 100
MAX_FILE_NAME = 100
MAX_ADDRESS = 2_000
MAX_REMOTE_ADDRESS = 500
# The largest whole number that a browser holds exactly.
MAX_NUMBER = 2**53 - 1
# What a person or a coordinator writes to an agent that works.
MAX_MESSAGE = 8_000
# What a user writes for the own agents.
MAX_OWN_TEXT = 10_000

_UNSENDABLE = re.compile("[\x00\ud800-\udfff]")
_VISIBLE = re.compile("[!-~]+")
_NOT_IN_A_PATH = re.compile(r"[\x00-\x1f\x7f\\]|\A[A-Za-z]:")
# The second one is the short name that Windows gives the same folder.
_GIT = frozenset({".git", "git~1"})
_REPLACEMENT = "\ufffd"
_CUT_NAME_END = "\u2026"


def _sendable(text: str) -> str:
    if _UNSENDABLE.search(text):
        raise ValueError("the text holds a character that cannot be stored")
    return text


def _without_outer_space(text: str) -> str:
    if text != text.strip():
        raise ValueError("the text begins or ends with white space")
    return text


def not_blank(text: str) -> str:
    """Return the text, or raise when it holds nothing but white space."""
    if not text.strip():
        raise ValueError("the text is empty")
    return text


def _without_two_dots(name: str) -> str:
    if ".." in name:
        raise ValueError("two dots follow each other")
    return name


def _as_branch(name: str) -> str:
    parts = name.split("/")
    if ".." in name or any(
        not part or part.startswith(".") or part.endswith((".", ".lock"))
        for part in parts
    ):
        raise ValueError("Git takes no branch with this name")
    return name


def _visible(secret: SecretStr) -> SecretStr:
    """Refuse what could end the line of a header or of a setting."""
    if not _VISIBLE.fullmatch(secret.get_secret_value()):
        raise ValueError("the secret holds a character other than visible ASCII")
    return secret


def _as_remote(address: str) -> str:
    if any(part in {".", ".."} for part in address.split("/")):
        raise ValueError("the address leads to another place than it says")
    return address


def _as_relative_path(path: str) -> str:
    if any(part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError("the path does not lead to one place below the repository")
    return path


BoundedText = Annotated[str, Field(max_length=MAX_TEXT), AfterValidator(_sendable)]
OwnText = Annotated[BoundedText, Field(max_length=MAX_OWN_TEXT)]
# What the server says to an agent of the files that came with a text.
MAX_FILES_IN_WORDS = 4_000
# The task of an agent or a text of a person, with these words.
MAX_WITH_FILES = MAX_TEXT + MAX_FILES_IN_WORDS
TextWithFiles = Annotated[
    str, Field(min_length=1, max_length=MAX_WITH_FILES), AfterValidator(_sendable)
]
LongText = Annotated[str, Field(max_length=MAX_LONG_TEXT), AfterValidator(_sendable)]


def _no_part(name: str) -> str:
    if name.casefold() in {"working-copy", "temp", "skills"}:
        raise ValueError("a part of a workplace has this name")
    return name


def _no_device(name: str) -> str:
    # Windows opens a device in place of such a file, whatever its ending is.
    if re.match(r"(con|prn|aux|nul|com\d|lpt\d)\.", name, re.IGNORECASE):
        raise ValueError("the name stands for a device")
    return name


Name = Annotated[str, Field(max_length=MAX_NAME), AfterValidator(_sendable)]
# A language as a person names it, in one line. Empty when none is set.
LanguageName = Annotated[
    str, Field(max_length=60, pattern=r"^[^\r\n]*$"), AfterValidator(_sendable)
]
# The name that Git gives a commit.
Commit = Annotated[str, Field(pattern=r"^([0-9a-f]{40}|[0-9a-f]{64})$")]
# The same, or so many characters from its beginning that it names one commit.
CommitHash = Annotated[str, Field(pattern=r"^[0-9a-f]{7,64}$")]
# A branch as Git names it.
AnyBranch = Annotated[str, Field(max_length=MAX_BRANCH), AfterValidator(_sendable)]
# The id that a model gives something, such as a call of a tool.
GivenId = Annotated[Name, Field(min_length=1), AfterValidator(_without_outer_space)]
Names = Annotated[tuple[Name, ...], Field(max_length=MAX_NAMES)]
# The address of a page of the web. It holds what can be seen in ASCII alone, as an
# address does when it is sent.
PageAddress = Annotated[
    str, Field(max_length=MAX_ADDRESS, pattern=r"^https?://[!-~]+$")
]
_PAGE_ADDRESS: TypeAdapter[str] = TypeAdapter(PageAddress)
# A name that is part of a branch or of a path: small letters and digits, in words
# joined by a hyphen. It leads out of no folder.
PlainName = Annotated[
    str, Field(max_length=MAX_PLAIN_NAME, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
]
# The folder of a repository, as a person named it. It leads to no other place.
RepositoryName = Annotated[
    str,
    Field(max_length=MAX_REPOSITORY_NAME, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$"),
    AfterValidator(_without_two_dots),
]
# The name of a link as somebody gives it. The tools for files take it in the place of
# a part of the workplace, so it cannot have the name of one. A stored link is read
# without this rule.
NewLinkName = Annotated[RepositoryName, AfterValidator(_no_part)]
# A file of a project: one word with an ending. It leads to no other place.
FileName = Annotated[
    str,
    Field(
        max_length=MAX_FILE_NAME,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)+$",
    ),
    AfterValidator(_no_device),
]
_FILE_NAME: TypeAdapter[str] = TypeAdapter(FileName)
_REPOSITORY_NAME: TypeAdapter[str] = TypeAdapter(RepositoryName)
_GIVEN_ID: TypeAdapter[str] = TypeAdapter(GivenId)
# A branch as a person names it. Git takes more, but none of these reads like an
# option or leads elsewhere.
BranchName = Annotated[
    str,
    Field(max_length=MAX_BRANCH, pattern=r"^[A-Za-z0-9_][A-Za-z0-9_./+-]*$"),
    AfterValidator(_as_branch),
]
_BRANCH_NAME: TypeAdapter[str] = TypeAdapter(BranchName)
_COMMIT_HASH: TypeAdapter[str] = TypeAdapter(CommitHash)
# The address of a repository at a Git server. It holds no user and no password, so
# that a text which shows it shows no credential.
RemoteAddress = Annotated[
    str,
    Field(
        max_length=MAX_REMOTE_ADDRESS,
        pattern=r"^https?://[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?"
        r"(/[A-Za-z0-9._~%+-]+)+$",
    ),
    AfterValidator(_as_remote),
]
# The name beside a password or a token. A colon would end it.
CredentialUser = Annotated[
    str, Field(min_length=1, max_length=MAX_NAME, pattern=r"^[!-9;-~]+$")
]
# A password or a token. No text shows it. Only the JSON of a form holds it, since a
# message has to carry it. A short one would be found in texts that have nothing to do
# with it.
CredentialSecret = Annotated[
    SecretStr,
    Field(min_length=8, max_length=2_000),
    AfterValidator(_visible),
    PlainSerializer(SecretStr.get_secret_value, when_used="json"),
]
# A file or a folder of a repository, with "/" between the parts. It begins at the
# top of the repository and leads to no place outside.
PaperPath = Annotated[
    str,
    Field(max_length=MAX_NAME, pattern=r"^[^\\:\x00-\x1f\x7f]+$"),
    AfterValidator(_sendable),
    AfterValidator(_as_relative_path),
]


class Text(BaseModel):
    """A text and the mark that says whether its end was cut off."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    text: BoundedText
    cut: bool


def is_page_address(text: object) -> TypeGuard[str]:
    """Say whether a text is the address of a page, in the form of the contract."""
    try:
        _PAGE_ADDRESS.validate_python(text, strict=True)
    except ValidationError:
        return False
    return True


def is_file_name(text: object) -> TypeGuard[str]:
    """Say whether a text can be the name of a file of a project."""
    return _fits(_FILE_NAME, text)


def is_repository_name(text: object) -> TypeGuard[str]:
    """Say whether a text can name a repository, or a folder that a person keeps."""
    return _fits(_REPOSITORY_NAME, text)


def is_branch_name(text: object) -> TypeGuard[str]:
    """Say whether a text can be the branch that a person names."""
    return _fits(_BRANCH_NAME, text)


def is_commit_hash(text: object) -> TypeGuard[str]:
    """Say whether a text can name a commit by its hash or by the beginning of it."""
    return _fits(_COMMIT_HASH, text)


def is_given_id(text: object) -> TypeGuard[str]:
    """Say whether a text can be an id that a message carries."""
    return _fits(_GIVEN_ID, text)


def is_safe_path(path: str) -> bool:
    """Say whether a file with this path lands below the folder that it is unpacked in.

    The parts of the path have a slash between them. A folder ``.git`` in it could name
    programs that Git runs there.
    """
    if _NOT_IN_A_PATH.search(path):
        return False
    # Windows cuts these characters off the end of a name, and what begins with a colon
    # names a part of the same folder.
    parts = [part.lower().partition(":")[0].rstrip(". ") for part in path.split("/")]
    return "" not in parts and not _GIT.intersection(parts)


def _fits(form: TypeAdapter[str], text: object) -> bool:
    try:
        form.validate_python(text, strict=True)
    except ValidationError:
        return False
    return True


def cut_text(text: str) -> Text:
    """Cut a text at ``MAX_TEXT`` characters and say whether it was cut."""
    return Text(
        text=_UNSENDABLE.sub(_REPLACEMENT, text[:MAX_TEXT]),
        cut=len(text) > MAX_TEXT,
    )


def cut_name(name: str, most: int = MAX_NAME) -> str:
    """Cut a name at ``most`` characters. A cut name ends with an ellipsis."""
    if len(name) > most:
        name = name[: most - 1] + _CUT_NAME_END
    return _UNSENDABLE.sub(_REPLACEMENT, name)


def cut_names(names: Iterable[str]) -> tuple[tuple[str, ...], bool]:
    """Keep the first ``MAX_NAMES`` names and say whether any was left out."""
    every = tuple(names)
    return tuple(cut_name(name) for name in every[:MAX_NAMES]), len(every) > MAX_NAMES
