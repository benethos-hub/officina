"""Choose files of a project for a person."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass

from benethos_officina_common.messaging.files import FileGroup, group_of
from benethos_officina_common.states import FileOrder
from benethos_officina_server.shared.files import StoredFile


@dataclass(frozen=True, kw_only=True)
class WantedFiles:
    """Which files a list holds, and in which order."""

    # Each of its words stands in the name, or in the title of the thread that saved
    # the file.
    text: str = ""
    # ``None`` leaves every group in.
    group: FileGroup | None = None
    order: FileOrder = FileOrder.NEWEST


@dataclass(frozen=True, kw_only=True)
class ChosenFiles:
    """Some files, whether others follow, and how many there are."""

    files: tuple[StoredFile, ...]
    more: bool
    # Whatever was wanted.
    total: int
    # Of those that hold the words.
    by_group: Counter[FileGroup]


def choose(
    files: Collection[StoredFile], wanted: WantedFiles, *, skip: int, most: int
) -> ChosenFiles:
    """Return at most so many of the files that are wanted, behind the first ones."""
    words = wanted.text.casefold().split()
    found = [one for one in files if hold(words, one.name, one.thread)]
    # Files that were saved at the same moment stay in the order of the names.
    found.sort(key=lambda one: (one.name.casefold(), one.name))
    if wanted.order == FileOrder.NEWEST:
        found.sort(key=lambda one: one.saved_at, reverse=True)
    fitting = [one for one in found if wanted.group in (None, group_of(one.name))]
    return ChosenFiles(
        files=tuple(fitting[skip : skip + most]),
        more=len(fitting) > skip + most,
        total=len(files),
        by_group=Counter(group_of(one.name) for one in found),
    )


def hold(words: Collection[str], name: str, thread: str | None = None) -> bool:
    """Say whether each word stands in a name or in the title of a thread.

    The words are in lower case.
    """
    whole = f"{name}\n{thread or ''}".casefold()
    return all(word in whole for word in words)
