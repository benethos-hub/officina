"""The parts of the workplace of an agent, each a folder of its own.

A container sees the whole workplace. So a command can take a part away or put a link
in its place that leads out. The folder of a part is therefore looked at each time
before the worker uses it.
"""

from __future__ import annotations

from contextlib import suppress
from pathlib import Path, PurePosixPath
from typing import Final, Literal, get_args

from benethos_officina_common.links import is_link

# What an agent can name as the place of a path.
Place = Literal["working-copy", "temp"]
PLACES: Final[tuple[Place, ...]] = get_args(Place)

# The copy of the repository. What lies here becomes the branch.
WORKING_COPY: Final = "working-copy"
# Work in between.
TEMP: Final = "temp"
# The files of the skills that the agent loaded.
SKILLS: Final = "skills"

# This one is no part that an agent works in. Programs keep here what they need again,
# such as a cache. The name keeps it out of a plain list of the parts.
CACHE: Final = ".cache"


class PartGoneError(Exception):
    """A part of a workplace is no folder of it any more."""


def part_in(path: str) -> Place | None:
    """Return the part that a path leads to as in a command, or ``None``.

    A command begins in one part and sees the other one beside it. There a file of the
    part for work in between is ``../temp/notes.txt``.
    """
    match PurePosixPath(path).parts:
        case ("..", name, *_):
            return next((one for one in PLACES if one == name), None)
    return None


def is_of_git(path: Path) -> bool:
    """Say whether a path leads to a folder ``.git`` or into one."""
    # Windows takes some other spellings for the same name.
    names = (part.split(":")[0].rstrip(". ").casefold() for part in path.parts)
    return ".git" in names


class Parts:
    """The parts of the workplace that lies in ``folder``.

    One for a project without a repository has no copy.
    """

    def __init__(self, folder: Path, *, has_copy: bool = True) -> None:
        self.folder = folder
        # The part in which an agent works when it names no other one.
        self.first = WORKING_COPY if has_copy else TEMP

    def of(self, place: Place | None) -> Path:
        """Return the folder of a place. Without one it is the working directory."""
        return self.temp if (place or self.first) == TEMP else self.working_copy

    @property
    def working_copy(self) -> Path:
        if self.first != WORKING_COPY:
            raise PartGoneError("This workplace has no working copy.")
        return self._looked_at(WORKING_COPY)

    @property
    def temp(self) -> Path:
        self._make(TEMP)
        return self._looked_at(TEMP)

    @property
    def skills(self) -> Path:
        self._make(SKILLS)
        return self._looked_at(SKILLS)

    def below_temp(self, folder: str) -> Path:
        """Return a folder in the part temp, which is made when it is not there."""
        _ = self.temp
        name = f"{TEMP}/{folder}"
        self._make(name)
        return self._looked_at(name)

    def make(self) -> None:
        """Make the folders that begin empty, unless they are there."""
        for name in (TEMP, SKILLS, CACHE):
            self._make(name)

    def _make(self, name: str) -> None:
        # An agent that tidies up can remove them. A closed workplace stays closed.
        with suppress(OSError):
            (self.folder / name).mkdir()

    def _looked_at(self, name: str) -> Path:
        part = self.folder / name
        if is_link(part) or not part.is_dir():
            raise PartGoneError(f"The part {name} of the workplace is no folder there.")
        return part
