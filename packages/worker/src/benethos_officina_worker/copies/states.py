"""Find the branches, the tags and the commits that a person can choose."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from pydantic import ValidationError

from benethos_officina_common.messaging.packs import (
    MAX_STATES,
    NamedState,
    StatesToChoose,
    WantedState,
)
from benethos_officina_worker.copies.git import GitError, OnMachine

# What Git says of a name: what it stands for. A tag with a text of its own stands for
# that text first, and then for what it was given to.
_FORM = "%(objecttype) %(objectname) %(*objecttype) %(*objectname) %(refname)"
# The branches that agents work on lie in this folder.
_OF_AGENTS = "officina/"


@dataclass(frozen=True)
class PlacesOfStates:
    """Where the branches and the tags lie in a repository."""

    branches: str = "refs/heads/"
    tags: str = "refs/tags/"


def states_in(repository: OnMachine, places: PlacesOfStates) -> StatesToChoose:
    """Return what can be chosen, the newest first, or raise ``GitError``.

    The branches that agents work on come after the others. Otherwise many runs would
    push the branches of a person out of the list.
    """
    branches = sorted(
        _named_in(repository, places.branches),
        key=lambda named: named[0].startswith(_OF_AGENTS),
    )
    tags = list(_named_in(repository, places.tags))
    first, more = _first(branches)
    first_tags, more_tags = _first(tags)
    return StatesToChoose(
        branches=first, more_branches=more, tags=first_tags, more_tags=more_tags
    )


def commit_of_state(
    repository: OnMachine, places: PlacesOfStates, wanted: WantedState
) -> str | None:
    """Return the commit that a person chose, or ``None`` when there is none.

    A hash that fits more than one commit names none. Raise ``GitError``.
    """
    if wanted.kind == "commit":
        return _commit_by_hash(repository, wanted.name)
    place = places.branches if wanted.kind == "branch" else places.tags
    return dict(_named_in(repository, f"{place}{wanted.name}", place)).get(wanted.name)


def _named_in(
    repository: OnMachine, where: str, place: str | None = None
) -> Iterator[tuple[str, str]]:
    """Return the names below a place with their commits, the newest first."""
    lines = repository.git(
        "for-each-ref", "--sort=-creatordate", f"--format={_FORM}", where
    )
    for line in lines.splitlines():
        kind, commit, inner_kind, inner, name = line.split(" ", 4)
        if kind == "tag":
            kind, commit = inner_kind, inner
        # A tag can name a file, which is no state of the repository.
        if kind == "commit":
            yield name.removeprefix(place or where), commit


def _first(named: list[tuple[str, str]]) -> tuple[tuple[NamedState, ...], int]:
    """Return what the list takes, and how many it leaves out."""
    taken: list[NamedState] = []
    for name, commit in named:
        if len(taken) == MAX_STATES:
            break
        # No message carries a name that is too long.
        try:
            taken.append(NamedState(name=name, commit=commit))
        except ValidationError:
            continue
    return tuple(taken), len(named) - len(taken)


def _commit_by_hash(repository: OnMachine, begins: str) -> str | None:
    # It names objects alone. A branch can have a name that looks like a hash.
    found = repository.git("rev-parse", f"--disambiguate={begins}").splitlines()
    commits = [one for one in found if _is_commit(repository, one)]
    return commits[0] if len(commits) == 1 else None


def _is_commit(repository: OnMachine, name: str) -> bool:
    try:
        return repository.git("cat-file", "-t", name) == "commit"
    except GitError:
        return False
