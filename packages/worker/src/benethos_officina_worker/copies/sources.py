"""Fetch public source code, so that an agent can read it.

Git runs in a container of its own that sees no folder of this machine. It gets no
credential of any kind. The files come out as an archive, without their history, and
no program of them is run.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import tarfile
import tempfile
import time
from collections.abc import Iterator
from operator import itemgetter
from pathlib import Path
from typing import IO, Final
from uuid import UUID, uuid4

from benethos_officina_worker.shared.containers import ContainerError, Containers
from benethos_officina_worker.shared.folders import Source

# How long the copy may take, in seconds.
WITHIN: Final = 120.0
# How large all files may be together, and how many there may be.
MOST_BYTES: Final = 100_000_000
MOST_FILES: Final = 20_000
# How old a copy may be that an agent is given, in seconds.
FRESH: Final = 86_400
# An agent can still read an older one while a newer one comes.
_KEPT: Final = 2 * FRESH
# An archive holds more than the files: a head for each of them, and its end.
_MOST_ARCHIVE: Final = MOST_BYTES + (MOST_FILES + 100) * 2_048

# The line in front of the archive. An agent hears the first signs, which Git takes for
# the whole name.
_COMMIT: Final = re.compile(rb"([0-9a-f]{12})[0-9a-f]*\n")
_LONGEST_LINE: Final = 100

_NO_REPOSITORY, _TOO_LARGE = 10, 11
# The arguments are the address, where its host was found, and the limits. In front of
# the archive comes a line with the commit. It is empty for a repository without one.
_PROGRAM: Final = f"""
export GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=/bin/false
export GIT_LFS_SKIP_SMUDGE=1
cd /tmp || exit 1
fetched() {{
  rm -rf source
  git -c "http.curloptResolve=$2" -c http.followRedirects=false \
    -c protocol.allow=never -c protocol.http.allow=always \
    -c protocol.https.allow=always -c core.hooksPath=/dev/null \
    -c core.symlinks=false -c credential.helper= \
    clone --quiet --depth 1 --single-branch --no-tags -- "$1" source
}}
fetched "$1" "$2" || fetched "$1.git" "$2" || exit {_NO_REPOSITORY}
commit=$(git -C source rev-parse --verify --quiet HEAD)
rm -rf source/.git
[ "$(du -sb source | cut -f 1)" -le "$3" ] || exit {_TOO_LARGE}
[ "$(find source -type f | wc -l)" -le "$4" ] || exit {_TOO_LARGE}
echo "$commit"
tar --create --file - --directory source .
"""


class SourceError(Exception):
    """Source code cannot be read. The text says why, in words for the model."""


class Sources:
    """The source code that the workers of this machine fetched.

    ``folder`` holds it. A project has copies of its own.
    """

    def __init__(self, folder: Path | None, containers: Containers | None) -> None:
        self._folder = folder
        self._containers = containers

    def fresh(self, project_id: UUID, address: str) -> Source | None:
        """Return the newest copy of an address, unless it is older than a day."""
        for made, copy in self._copies_of(project_id, address):
            if time.time() - made < FRESH:
                return copy
        return None

    def fetch(self, project_id: UUID, address: str, resolved: str) -> Source:
        """Fetch the files of an address and return them with their commit.

        ``resolved`` says where its host was found, as ``host:port:addresses``, with
        commas between the addresses. Git asks no other one. Raise ``SourceError``.
        """
        if self._folder is None or self._containers is None:
            raise SourceError("This worker cannot fetch source code.")
        place = self._place(project_id, address)
        place.mkdir(parents=True, exist_ok=True)
        new = place / f".{uuid4().hex}"
        try:
            with tempfile.TemporaryFile() as archive:
                _ask(self._containers, archive, address, resolved)
                archive.seek(0)
                commit = _commit_in(archive)
                _unpack(archive, new)
            made = place / f"{time.time_ns()}-{commit or ''}"
            new.rename(made)
        finally:
            shutil.rmtree(new, ignore_errors=True)
        for age, copy in list(self._copies_of(project_id, address)):
            if time.time() - age > _KEPT:
                shutil.rmtree(copy.path, ignore_errors=True)
        return Source(made, commit)

    def _copies_of(
        self, project_id: UUID, address: str
    ) -> Iterator[tuple[float, Source]]:
        """Return when each copy was made, the newest first. Its name says so."""
        if self._folder is None:
            return
        place = self._place(project_id, address)
        found = []
        for copy in place.iterdir() if place.is_dir() else ():
            made, _, commit = copy.name.partition("-")
            # One that is not ready begins with a dot.
            if made.isdigit():
                found.append((int(made), Source(copy, commit or None)))
        for since, source in sorted(found, key=itemgetter(0), reverse=True):
            yield since / 1e9, source

    def _place(self, project_id: UUID, address: str) -> Path:
        name = hashlib.sha256(f"{project_id} {address}".encode()).hexdigest()[:32]
        return Path(self._folder or "") / "sources" / name


def _ask(
    containers: Containers, archive: IO[bytes], address: str, resolved: str
) -> None:
    """Have Git write the files into an archive, or raise ``SourceError``."""
    limits = (str(MOST_BYTES), str(MOST_FILES))
    words = ("sh", "-c", _PROGRAM, "sh", address, resolved, *limits)
    try:
        code = containers.fetch(archive, _MOST_ARCHIVE, WITHIN, *words)
    except ContainerError as error:
        raise SourceError(f"It could not be fetched. {error}") from None
    if code == _NO_REPOSITORY:
        raise SourceError(
            "It leads to no Git repository that is open to everybody, or that is too"
            " large to be fetched."
        )
    if code == _TOO_LARGE:
        raise SourceError(
            f"The source code has more than {MOST_BYTES // 1_000_000} megabytes or more"
            f" than {MOST_FILES} files."
        )
    # The codes with which ``timeout`` ends a program.
    if code in {124, 137}:
        raise SourceError(f"It did not come within {WITHIN:.0f} seconds.")
    if code:
        raise SourceError("It could not be packed.")


def _commit_in(packed: IO[bytes]) -> str | None:
    """Read the line in front of the archive. Return the beginning of the commit."""
    found = _COMMIT.fullmatch(packed.readline(_LONGEST_LINE))
    return None if found is None else found[1].decode()


def _unpack(archive: IO[bytes], folder: Path) -> None:
    """Unpack plain files and folders alone. The other side chose what is in it."""
    folder.mkdir()
    try:
        with tarfile.open(fileobj=archive, mode="r:") as packed:
            count = 0
            for one in packed:
                if one.isfile() or one.isdir():
                    count += one.isfile()
                    if count > MOST_FILES:
                        raise SourceError(f"It has more than {MOST_FILES} files.")
                    packed.extract(one, folder, filter="data")
    except (tarfile.TarError, OSError) as error:
        name = type(error).__name__
        raise SourceError(f"Its files could not be stored ({name}).") from None
