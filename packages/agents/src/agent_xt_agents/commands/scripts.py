"""What the judge of a command reads before it decides.

An agent often writes a script and runs it with its next command. The words of that
command do not say what the script does.
"""

from __future__ import annotations

import asyncio
import codecs
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.shared.below import open_to_read, root_of
from agent_xt_agents.shared.containers import INSIDE
from agent_xt_agents.shared.parts import Parts, is_of_git
from agent_xt_common.texts import MAX_TEXT

# So many files the judge reads for one command.
MOST_FILES = 3
# The room for the text in one answer. The rest is for the note at its end.
_ROOM = MAX_TEXT - 200
# The judge reads this last. A harmless beginning says nothing about the rest.
_CUT = "[The file goes on. You have not seen the rest and do not know what it does.]"
# UTF-8 has at most four bytes for a character.
_MOST_BYTES = 4 * MAX_TEXT


class Scripts:
    """The files of a workplace, for the judge of one command.

    ``strike`` takes the credential for the remote out of a text.
    """

    def __init__(
        self, parts: Parts, strike: Callable[[str], str] | None = None
    ) -> None:
        self._parts = parts
        self._strike = strike
        self._left = MOST_FILES

    async def read_script(self, path: str) -> str:
        """Read a text file in the workplace of the agent, such as a script.

        Args:
            path: The path as the command would use it. A relative one counts from the
                folder in which the command begins.
        """
        if not self._left:
            raise ToolFailed(
                f"You have read {MOST_FILES} files for this command. Decide now."
            )
        # A model can ask for several files at the same time.
        self._left -= 1
        try:
            return await asyncio.to_thread(self._text_of, path)
        except ToolFailed:
            # Only a file that it got to see counts.
            self._left += 1
            raise

    def _text_of(self, path: str) -> str:
        root = root_of(self._parts.folder)
        file = self._place_of(root, path)
        try:
            with open_to_read(root, file) as opened:
                data = opened.read(_MOST_BYTES + 1)
        except (FileNotFoundError, NotADirectoryError):
            raise ToolFailed(
                f"There is no file {path}. The command begins in {self._begins_at}."
            ) from None
        except IsADirectoryError:
            raise ToolFailed(f"{path} is a folder. Name a file.") from None
        except OSError:
            raise ToolFailed(f"{path} cannot be read.") from None
        whole = len(data) <= _MOST_BYTES
        text = _decoded(data, whole=whole)
        if text is None:
            raise ToolFailed(f"{path} is no text in UTF-8.")
        if self._strike is not None:
            # This comes before the cut. A short piece of a credential is not found.
            text = self._strike(text)
        if not whole or len(text) > _ROOM:
            return f"{text[:_ROOM]}\n{_CUT}"
        return text or "The file is empty."

    @property
    def _begins_at(self) -> PurePosixPath:
        """The folder in the container where a command begins."""
        return PurePosixPath(INSIDE, self._parts.first)

    def _place_of(self, root: Path, path: str) -> Path:
        """Return where a file lies, or refuse one that the judge does not read."""
        try:
            if "\0" in path:
                raise ValueError("no path holds a null character")
            named = (self._begins_at / path).relative_to(INSIDE)
            # A link is followed before the path goes up from there, as in a shell.
            file = (root / named).resolve()
            place = file.relative_to(root)
        except (OSError, ValueError):
            raise ToolFailed(f"Only files below {INSIDE} can be read.") from None
        if is_of_git(place):
            raise ToolFailed("What lies in a folder .git is not shown.")
        return file


def _decoded(data: bytes, *, whole: bool) -> str | None:
    """Return the text of a file or of its beginning, or ``None`` for no text."""
    try:
        # The last character of a beginning can be cut in two.
        text = codecs.getincrementaldecoder("utf-8")().decode(data, final=whole)
    except UnicodeDecodeError:
        return None
    return None if "\0" in text else text
