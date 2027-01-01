"""Fetch from the remote of a project into its folder at the worker, and push there.

What is fetched lies beside the branches of the folder. No branch of a person moves.
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from contextlib import suppress
from hashlib import sha256
from pathlib import Path

from benethos_officina_common.messaging.turns import Remote, RemoteState
from benethos_officina_worker.copies.branches import commit_of
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import FETCH, GitError, OnMachine
from benethos_officina_worker.shared.signing_in import SignIn

# Two workers that fetch into one folder at the same time can be in each other's way.
_ATTEMPTS = 3
_BETWEEN = 1.0
# So many seconds the beginning of a run waits for the tags at most.
_FOR_TAGS = 30.0
_HEADS = "refs/heads/"
_LISTED = re.compile(r"([0-9a-f]{40}|[0-9a-f]{64})\t([!-~]+)")


def place_of(address: str) -> str:
    """Return where the branches of a remote lie in a folder.

    Projects with other remotes can share the folder.
    """
    return f"refs/officina/remotes/{sha256(address.encode()).hexdigest()[:12]}/"


def tags_of(address: str) -> str:
    """Return where the tags of a remote lie in a folder.

    They do not lie among the tags of the folder. Those belong to the person who keeps
    it, and every copy of an agent gets them.
    """
    return f"refs/officina/tags/{sha256(address.encode()).hexdigest()[:12]}/"


def _named_by(address: str) -> str:
    """Return the reference that keeps which branch a remote named last."""
    # Beside the branches, since a fetch removes there what the remote does not have.
    return f"refs/officina/named/{sha256(address.encode()).hexdigest()[:12]}"


def fetched_branch(repository: OnMachine, remote: Remote) -> str | None:
    """Return the branch that a run would start from, without a request to the remote.

    ``None`` says that nothing was fetched yet, or that the remote was not asked yet
    which branch it names.
    """
    place = place_of(remote.address)
    if not repository.git("for-each-ref", "--count=1", "--format=%(refname)", place):
        return None
    if remote.branch is not None:
        return remote.branch
    try:
        named = repository.git("symbolic-ref", "--quiet", _named_by(remote.address))
    except GitError:
        return None
    return named.removeprefix(place)


def fetch(folder: Path, remote: Remote, sign_in: SignIn | None) -> RemoteState | None:
    """Fetch every branch of a remote. Return the state of the one it names.

    Without a name that is the branch that the remote names itself. Return ``None`` when
    there is no such branch. Raise ``CopyError`` with a reason for a person when the
    remote does not answer.
    """
    repository, place = OnMachine(folder, sign_in), place_of(remote.address)
    branch = remote.branch or _head_of(repository, remote.address, sign_in)
    for attempt in range(_ATTEMPTS):
        try:
            repository.git(
                *(*FETCH, "--prune", "--", remote.address),
                f"+{_HEADS}*:{place}*",
            )
            break
        except GitError as error:
            if attempt == _ATTEMPTS - 1 or not error.is_about("cannot lock ref"):
                raise CopyError(_reason(error, sign_in)) from None
        time.sleep(_BETWEEN)
    _fetch_tags(repository, remote.address)
    if branch is None:
        return None
    if remote.branch is None:
        # Another worker can write the same at the same time.
        with suppress(GitError):
            repository.git(
                "symbolic-ref", _named_by(remote.address), f"{place}{branch}"
            )
    commit = commit_of(repository, f"{place}{branch}")
    return None if commit is None else RemoteState(branch=branch, commit=commit)


def _fetch_tags(repository: OnMachine, address: str) -> None:
    """Fetch the tags of a remote, for a person who takes its files along.

    No run needs them. So one begins without them when they do not come, or not soon.
    """
    with suppress(GitError):
        repository.git(
            *(*FETCH, "--prune", "--", address),
            # One that moved at the remote moves here too.
            f"+refs/tags/*:{tags_of(address)}*",
            at_most=_FOR_TAGS,
        )


def branches_at(folder: Path, address: str, sign_in: SignIn | None) -> dict[str, str]:
    """Ask a remote for its branches and their commits, or raise ``GitError``.

    ``folder`` is any folder. No repository is needed.
    """
    said = OnMachine(folder, sign_in).git("ls-remote", "--heads", "--", address)
    return {name.removeprefix(_HEADS): commit for name, commit in _listed(said).items()}


def references_at(
    folder: Path, address: str, sign_in: SignIn | None, pattern: str
) -> dict[str, str]:
    """Ask a remote for the references that fit a pattern, with their commits.

    Git takes a pattern for the end of a name, so more can come than it says. Raise
    ``GitError``. ``folder`` is any folder. No repository is needed.
    """
    said = OnMachine(folder, sign_in).git("ls-remote", "--", address, pattern)
    return _listed(said)


def object_format(folder: Path, address: str, sign_in: SignIn | None) -> str:
    """Ask a remote how it names its commits, in the word that ``git init`` takes.

    Raise ``CopyError``. ``folder`` is any folder. No repository is needed.
    """
    try:
        heads = branches_at(folder, address, sign_in)
    except GitError as error:
        raise CopyError(_reason(error, sign_in)) from None
    return "sha256" if any(len(one) == 64 for one in heads.values()) else "sha1"


def _listed(said: str) -> dict[str, str]:
    """Return the commits by the names of their references, or raise ``GitError``."""
    listed = {}
    for line in said.splitlines():
        if (found := _LISTED.fullmatch(line)) is None:
            raise GitError("ls-remote")
        listed[found[2]] = found[1]
    return listed


def push(
    folder: Path,
    address: str,
    sign_in: SignIn | None,
    what: str,
    options: Sequence[str] = (),
) -> str:
    """Push one commit to one place and return the answer of the remote.

    ``what`` is a commit and the full name of a reference. Nothing else is pushed,
    whatever the settings of the folder say. Raise ``GitError``.
    """
    return OnMachine(folder, sign_in).said_beside(
        # An empty value takes away what the settings of the folder name.
        *("-c", "push.pushOption="),
        *("push", "--no-verify", "--no-signed", "--no-follow-tags"),
        "--recurse-submodules=no",
        *(f"--push-option={one}" for one in options),
        *("--", address, what),
    )


def own_branch_of(folder: Path, address: str, sign_in: SignIn | None) -> str | None:
    """Ask a remote for the branch that it names itself. An empty one has none.

    Raise ``CopyError``. ``folder`` is any folder. No repository is needed.
    """
    return _head_of(OnMachine(folder, sign_in), address, sign_in)


def _head_of(repository: OnMachine, address: str, sign_in: SignIn | None) -> str | None:
    """Ask a remote for the branch that it names itself. An empty one has none."""
    try:
        said = repository.git("ls-remote", "--symref", "--", address, "HEAD")
    except GitError as error:
        raise CopyError(_reason(error, sign_in)) from None
    for line in said.splitlines():
        words = line.split()
        if words[0] == "ref:" and words[1].startswith(_HEADS):
            return words[1].removeprefix(_HEADS)
    return None


def _reason(error: GitError, sign_in: SignIn | None) -> str:
    """Say to a person why a remote gave nothing. The log says more."""
    if error.is_about("Authentication failed", "could not read Username"):
        if sign_in is None:
            # A Git server says the same for a repository that is not there.
            return (
                "The remote asks for a credential, and the project has none. When the"
                " repository is open to everybody, look at the address."
            )
        return "The remote refused the credential of the project."
    if error.is_about("error: 403"):
        return "The credential of the project may not read the remote."
    if error.is_about("not found"):
        return "The remote has no such repository, or the credential does not reach it."
    # A Git server that sends to another address is not followed.
    return (
        "The remote of the project could not be reached. The address has to be the one"
        " for cloning, which at some servers ends with .git."
    )
