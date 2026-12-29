"""Clone a repository for an agent and bring its work back as a branch."""

from __future__ import annotations

from itertools import count
from pathlib import Path
from uuid import UUID

from agent_xt_agents.copies.git import GitError, OnMachine, Repository


def branch_of(run_id: UUID, owner: UUID) -> str:
    """Return the name of the branch on which the agents of a copy work."""
    return f"agent-xt/{run_id.hex[:8]}/{owner.hex[:8]}"


def clone(origin: Path, folder: Path, branch: str, owner: UUID) -> str:
    """Clone a repository, begin a branch and return its first commit."""
    OnMachine(folder.parent).git(
        # The log of a clone would name the folder that it was made from.
        *("-c", "core.logAllRefUpdates=false"),
        *("clone", "--quiet"),
        # Otherwise a clone on the same disk shares files with its origin.
        "--no-local",
        # No hooks from the settings of the machine.
        "--template=",
        *("--", str(origin), str(folder)),
    )
    copy = OnMachine(folder)
    copy.git("remote", "remove", "origin")
    return _begin(copy, branch, "HEAD", owner)


def unpack(origin: Repository, folder: Path, branch: str, owner: UUID) -> str:
    """Do the same without running Git on this machine in the origin.

    The last commit crosses with everything before it, and so do the tags.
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
        origin.git("bundle", "create", "--quiet", "-", "HEAD", "--tags", target=packed)
        copy.take(packed, "+HEAD:refs/heads/begin", "+refs/tags/*:refs/tags/*")
    finally:
        packed.unlink(missing_ok=True)
    start = _begin(copy, branch, "begin", owner)
    copy.git("branch", "--quiet", "--delete", "--force", "begin")
    return start


def _begin(copy: Repository, branch: str, where: str, owner: UUID) -> str:
    copy.git("config", "user.name", "An agent of agent-xt")
    copy.git("config", "user.email", f"agent-{owner.hex[:8]}@example.org")
    copy.git("switch", "--quiet", "--create", branch, where)
    return copy.git("rev-parse", "HEAD")


def commit_the_rest(copy: Repository, start: str) -> str | None:
    """Commit what is not committed. Return the last commit of the copy.

    Return ``None`` when it holds nothing new since the commit ``start``.
    """
    copy.git("add", "--all")
    if copy.git("status", "--porcelain"):
        message = "Keep what the agent did not commit"
        copy.git("commit", "--quiet", "--message", message)
    if copy.git("rev-list", "--count", "HEAD", f"^{start}") == "0":
        return None
    return copy.git("rev-parse", "HEAD")


def give_branch(
    copy: Repository,
    origin: Repository,
    branch: str,
    commit: str,
    start: str,
    packed: Path,
) -> str:
    """Bring the work of a copy into its origin and return the name of the branch.

    The work crosses as the file ``packed``. A name that stands for other work in
    the origin gets a number at its end.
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
            *("bundle", "create", "--quiet", "-", "HEAD", f"^{start}"), target=packed
        )
        origin.take(packed, f"HEAD:refs/heads/{name}")
    finally:
        packed.unlink(missing_ok=True)
    if stored_commit(origin, name) != commit:
        # Something changed the copy in between.
        raise GitError("fetch")
    return name


def stored_commit(repository: Repository, branch: str) -> str | None:
    """Return the last commit of a branch, or ``None`` when there is none."""
    line = repository.git(
        "for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}"
    )
    return line or None
