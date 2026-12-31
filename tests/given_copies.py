"""The copies of a run on one repository, for the tests of the worker."""

from __future__ import annotations

import subprocess
from pathlib import Path

from benethos_officina_common.messaging.turns import Source
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.containers import Containers
from given_messages import given

_AUTHOR = ("-c", "user.name=A person", "-c", "user.email=person@example.org")


def copies_of(
    repository: Path, folder: Path | None = None, containers: Containers | None = None
) -> Copies:
    """Return the copies of a run that works on a repository as it stands."""
    source = given(
        Source,
        repository=repository.name,
        branch=None,
        commit=None,
        thread_branch=None,
        remote=None,
    )
    return Copies(Repositories(repository.parent), folder, containers, source)


def make_repository(folder: Path) -> None:
    """Make a repository of a folder and commit what lies in it."""
    for arguments in (
        ("init", "--quiet", "--initial-branch=main"),
        ("add", "--all"),
        (*_AUTHOR, "commit", "--quiet", "--allow-empty", "--message", "Begin"),
    ):
        subprocess.run(["git", *arguments], cwd=folder, check=True)


def reading_of(folder: Path) -> Copies:
    """Return the copies of a run whose agents only read what lies in a folder.

    The folder becomes a repository when it is none. They see it as it stands.
    """
    if not (folder / ".git").exists():
        make_repository(folder)
    return copies_of(folder)
