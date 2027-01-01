"""Clone a repository for an agent and bring its work back as a branch."""

from __future__ import annotations

import logging
from itertools import count
from pathlib import Path
from uuid import UUID

from benethos_officina_common.messaging.event_data import ThreadBranchData
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.git import (
    FETCH,
    GitError,
    OnMachine,
    Repository,
)
from benethos_officina_worker.copies.inner_repositories import (
    dissolve_inner_repositories,
)
from benethos_officina_worker.copies.large_files import leave_out_large_files

# How a copy names the branch that the threads of its project start from. The rules for
# commands let an agent merge it by this name alone.
_START = "refs/remotes/officina/start"
# The log of a clone would name the folder that it was made from.
_WITHOUT_LOG = ("-c", "core.logAllRefUpdates=false")

# Small faults that old programs left in a history. None of them leads to a place or to
# a program. Everything else that Git finds is refused.
_HARMLESS = (
    "zeroPaddedFilemode",
    "zeroPaddedDate",
    "missingSpaceBeforeDate",
    "missingSpaceBeforeEmail",
    "badTimezone",
    "missingEmail",
    "missingNameBeforeEmail",
    "badEmail",
    "badName",
    "multipleAuthors",
)
_OLD_HISTORY = tuple(
    word for one in _HARMLESS for word in ("-c", f"fetch.fsck.{one}=ignore")
)

_log = logging.getLogger(__name__)


def folder_of(run_id: UUID) -> str:
    """Return what the names of all branches of a run begin with."""
    return f"officina/{run_id.hex[:8]}"


def branch_of(run_id: UUID, owner: UUID) -> str:
    """Return the name of the branch on which the agents of a copy work."""
    return f"{folder_of(run_id)}/{owner.hex[:8]}"


class CommitGoneError(GitError):
    """The commit at which a run or an agent begins is in no branch any more."""

    def __init__(self) -> None:
        super().__init__(
            "The commit at which the work begins is in no branch of the repository"
            " any more."
        )


def clone(
    origin: Path,
    folder: Path,
    branch: str,
    owner: UUID,
    commit: str | None = None,
    place: str | None = None,
) -> str:
    """Clone a repository, begin a branch and return its first commit.

    The branch begins at ``commit``, or at what is checked out in the repository.
    ``place`` is where the branches of a remote lie there. They come along.
    """
    copy = _clone(origin, folder, place)
    if commit is not None:
        _look_for(copy, commit)
    return _begin(copy, branch, commit or "HEAD", owner)


def name_start(origin: Path, folder: Path, start_branch: str | None) -> None:
    """Give a copy the newest commit of the branch that threads start from, by a name.

    Without a branch it is what is checked out in the origin. A copy can do without the
    name, so a branch that is gone does not stop the work.
    """
    begin = "HEAD"
    if start_branch is not None:
        begin = f"refs/heads/{start_branch}"
        # A fetch that fails leaves a program behind for a moment. On Windows it keeps
        # the folder of the copy from getting its name.
        if stored_commit(OnMachine(origin), start_branch) is None:
            _log.warning("A copy was made without the start of its project.")
            return
    OnMachine(folder).git(
        *(*_WITHOUT_LOG, *FETCH, "--", str(origin), f"+{begin}:{_START}")
    )


def clone_files(
    origin: Path, folder: Path, commit: str, place: str | None = None
) -> None:
    """Write the files of a commit into a new folder, without their history.

    A clone has none of the settings of its origin. So no filter runs that they
    name.
    """
    copy = _clone(origin, folder, place)
    _look_for(copy, commit)
    copy.git("switch", "--quiet", "--detach", commit)
    remove_folder(folder / ".git")


def _look_for(copy: Repository, commit: str) -> None:
    try:
        copy.git("cat-file", "-e", f"{commit}^{{commit}}")
    except GitError:
        raise CommitGoneError from None


def _clone(origin: Path, folder: Path, place: str | None) -> Repository:
    OnMachine(folder.parent).git(
        *_WITHOUT_LOG,
        *("clone", "--quiet", "--no-checkout"),
        # Otherwise a clone on the same disk shares files with its origin.
        "--no-local",
        # No hooks from the settings of the machine.
        "--template=",
        *("--", str(origin), str(folder)),
    )
    copy = OnMachine(folder)
    copy.git("remote", "remove", "origin")
    if place is not None:
        branches = f"+{place}*:refs/remotes/origin/*"
        copy.git(*_WITHOUT_LOG, *FETCH, "--", str(origin), branches)
    return copy


def unpack(origin: Repository, folder: Path, branch: str, owner: UUID) -> str:
    """Do the same without running Git on this machine in the origin.

    The last commit crosses with everything before it. So do the tags and what the
    origin knows of the branches of the remote.
    """
    form = origin.git("rev-parse", "--show-object-format")
    if form not in {"sha1", "sha256"}:
        raise GitError("rev-parse")
    OnMachine(folder.parent).git(
        *("init", "--quiet", "--template=", f"--object-format={form}"),
        *("--", str(folder)),
    )
    copy, packed = OnMachine(folder), folder.with_suffix(".bundle")
    try:
        crosses = ("HEAD", "--tags", "--remotes=origin")
        origin.git("bundle", "create", "--quiet", "-", *crosses, target=packed)
        same = (f"+{one}:{one}" for one in ("refs/tags/*", "refs/remotes/origin/*"))
        # A log would name the machine and its folder, and the agent can read it.
        settings = (*_WITHOUT_LOG, *_OLD_HISTORY)
        copy.take(packed, "+HEAD:refs/heads/begin", *same, settings=settings)
    finally:
        packed.unlink(missing_ok=True)
    start = _begin(copy, branch, "begin", owner)
    copy.git("branch", "--quiet", "--delete", "--force", "begin")
    return start


def _begin(copy: Repository, branch: str, where: str, owner: UUID) -> str:
    name, address = "An agent of Officina", f"agent-{owner.hex[:8]}@example.org"
    # A model gives a name out of habit, with ``user.name``. Git takes the other two
    # first. They count in this copy alone, so a test of the project can use any name.
    for who in ("user", "author", "committer"):
        copy.git("config", f"{who}.name", name)
        copy.git("config", f"{who}.email", address)
    copy.git("switch", "--quiet", "--create", branch, where)
    return copy.git("rev-parse", "HEAD")


def commit_the_rest(
    copy: Repository, workplace: Path, start: str, largest_file: int | None = None
) -> str | None:
    """Commit what is not committed. Return the last commit of the copy.

    ``workplace`` is the folder that holds the copy. The files of a repository inside of
    the copy come along, and a second working tree of the copy does not. A file with
    more bytes than ``largest_file`` is left out. Return ``None`` when the copy holds
    nothing new since the commit ``start``.
    """
    dissolve_inner_repositories(copy, workplace, start)
    copy.git("add", "--all")
    if largest_file is not None and (
        left_out := leave_out_large_files(copy, largest_file)
    ):
        _log.warning("%s files are too large and were not committed.", left_out)
    if copy.git("diff", "--cached", "--name-only"):
        message = "Keep what the agent did not commit"
        copy.git("commit", "--quiet", "--message", message)
    if copy.git("rev-list", "--count", "HEAD", f"^{start}") == "0":
        return None
    return copy.git("rev-parse", "HEAD")


def comes_along(copy: Repository, path: str) -> bool:
    """Say whether Git has a file of a copy or would commit it with the rest.

    ``path`` begins at the top of the copy. Git leaves out what it ignores. It also
    leaves out what belongs to another repository inside of the copy, as long as that
    one is there.
    """
    found = copy.git(
        *("--literal-pathspecs", "ls-files", "--cached", "--others"),
        *("--exclude-standard", "-z", "--", path),
    )
    return path in found.split("\0")


def give_branch(
    copy: Repository,
    origin: Repository,
    branch: str,
    commit: str,
    start: str,
    packed: Path,
    given: str = "HEAD",
) -> str:
    """Bring work of a copy into its origin and return the name of the branch.

    ``given`` is what the copy calls it, and ``commit`` is its last commit. The work
    crosses as the file ``packed``. A name that stands for other work in the origin
    gets a number at its end.
    """
    name = branch
    for number in count(2):
        known = stored_commit(origin, name)
        if known == commit:
            return name
        if known is None:
            break
        name = f"{branch}-{number}"
    try:
        # The origin has the first commit and everything before it.
        copy.git(
            *("bundle", "create", "--quiet", "-", given, f"^{start}"), target=packed
        )
        origin.take(packed, f"{given}:refs/heads/{name}")
    finally:
        packed.unlink(missing_ok=True)
    there = stored_commit(origin, name)
    if there != commit:
        # Something changed the copy in between. What came is no work of the agent.
        if there is not None:
            origin.git("update-ref", "-d", f"refs/heads/{name}", there)
        raise GitError("fetch")
    return name


def move_branch(origin: Repository, branch: str, work: str) -> ThreadBranchData | None:
    """Move the branch of a thread to the branch ``work``, forward only.

    Return what became of it, or ``None`` when there is none and Git makes none.
    """
    while True:
        known = stored_commit(origin, branch)
        if known is not None:
            if _holds(origin, branch, work):
                return ThreadBranchData(branch=branch, outcome="moved")
            if not _holds(origin, work, branch):
                return ThreadBranchData(branch=branch, outcome="beside")
        try:
            # Git itself refuses to move a branch that is checked out somewhere, or
            # one that would lose a commit.
            origin.git(*FETCH, ".", f"refs/heads/{work}:refs/heads/{branch}")
        except GitError:
            # Another worker or a person can have been faster.
            if stored_commit(origin, branch) != known:
                continue
            if known is None:
                return None
            return ThreadBranchData(branch=branch, outcome="in_use")


def _holds(repository: Repository, branch: str, other: str) -> bool:
    """Say whether a branch has every commit of another one."""
    missing = repository.git(
        "rev-list", "--count", f"refs/heads/{other}", f"^refs/heads/{branch}"
    )
    return missing == "0"


def stored_commit(repository: Repository, branch: str) -> str | None:
    """Return the last commit of a branch, or ``None`` when there is none."""
    return commit_of(repository, f"refs/heads/{branch}")


def commit_of(repository: Repository, name: str) -> str | None:
    """Do the same for a branch by its full name."""
    # The branches of a folder with this name are listed too.
    lines = repository.git("for-each-ref", "--format=%(refname) %(objectname)", name)
    return dict(line.split(" ") for line in lines.splitlines()).get(name)


def holds(repository: Repository, commit: str, other: str) -> bool:
    """Say whether a commit has another one and everything before that."""
    return repository.git("rev-list", "--count", other, f"^{commit}") == "0"
