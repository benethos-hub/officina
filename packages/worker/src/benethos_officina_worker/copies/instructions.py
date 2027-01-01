"""The file with instructions for agents that a repository holds."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from benethos_officina_worker.copies.git import OnMachine

# The open format for such a file. It lies at the top of the repository.
NAME: Final = "AGENTS.md"
# The most bytes that an agent is given. Every request to its model holds them.
LARGEST: Final = 32 * 1024
# A link leads somewhere else, and a folder or another repository is no file.
_FILES: Final = frozenset({"100644", "100755"})


@dataclass(frozen=True)
class InstructionsFound:
    """What such a file says."""

    text: str
    # How many bytes the whole file has, when the text is only its beginning.
    cut_from: int | None = None


def instructions_at(repository: OnMachine, commit: str) -> InstructionsFound | None:
    """Return the instructions that a repository holds at a commit, if there are any.

    A file without a text counts as none. Raise ``GitError``.
    """
    listed = repository.git("ls-tree", "--long", commit, "--", NAME)
    if not listed:
        return None
    mode, _, name, size = listed.partition("\t")[0].split()
    if mode not in _FILES:
        return None
    with repository.objects() as store:
        content = next(store.read(name, LARGEST), b"")
    whole = int(size) <= LARGEST
    if not whole:
        # Without the end of a line the cut can go through a character.
        content = content[: content.rfind(b"\n") + 1] or content
    if b"\0" in content:
        return None
    text = content.decode("utf-8-sig", errors="replace").strip()
    return InstructionsFound(text, None if whole else int(size)) if text else None
