"""Clone a repository for an agent and bring its work back as a branch."""

from __future__ import annotations

from itertools import count
from pathlib import Path
from uuid import UUID

from agent_xt_agents.copies.git import git


def branch_of(run_id: UUID, owner: UUID) -> str:
    """Return the name of the branch on which the agents of a copy work."""
    return f"agent-xt/{run_id.hex[:8]}/{owner.hex[:8]}"


def clone(origin: Path, folder: Path, branch: str, owner: UUID) -> str:
    """Clone a repository, begin a branch and return its first commit."""
    git(
        folder.parent,
        # The log of a clone would name the folder that it was made from.
        *("-c", "core.logAllRefUpdates=false"),
        *("clone", "--quiet"),
        # Otherwise a clone on the same disk shares files with its origin.
        "--no-local",
        # No hooks from the settings of the machine.
        "--template=",
        *("--config", "user.name=An agent of agent-xt"),
        *("--config", f"user.email=agent-{owner.hex[:8]}@example.org"),
        *("--", str(origin), str(folder)),
    )
    git(folder, "remote", "remove", "origin")
    git(folder, "switch", "--quiet", "--create", branch, "HEAD")
    return git(folder, "rev-parse", "HEAD")


def commit_the_rest(folder: Path, start: str) -> str | None:
    """Commit what is not committed. Return the last commit of the copy.

    Return ``None`` when it holds nothing new since the commit ``start``.
    """
    git(folder, "add", "--all")
    if git(folder, "status", "--porcelain"):
        message = "Keep what the agent did not commit"
        git(folder, "commit", "--quiet", "--message", message)
    if git(folder, "rev-list", "--count", "HEAD", f"^{start}") == "0":
        return None
    return git(folder, "rev-parse", "HEAD")


def give_branch(
    folder: Path, origin: Path, branch: str, commit: str, start: str
) -> str:
    """Bring the work of a copy into its origin and return the name of the branch.

    The work crosses as one packed file. A name that stands for other work in the
    origin gets a number at its end.
    """
    name = branch
    for number in count(2):
        known = stored_commit(origin, name)
        if known == commit:
            return name
        if known is None:
            break
        name = f"{branch}-{number}"
    packed = folder.with_suffix(".bundle")
    try:
        # The origin has the first commit and everything before it.
        git(folder, "bundle", "create", "--quiet", str(packed), "HEAD", f"^{start}")
        git(
            origin,
            *("-c", "transfer.fsckObjects=true"),
            *("fetch", "--quiet", "--no-tags", "--no-write-fetch-head"),
            *(str(packed), f"HEAD:refs/heads/{name}"),
        )
    finally:
        packed.unlink(missing_ok=True)
    return name


def stored_commit(repository: Path, branch: str) -> str | None:
    """Return the last commit of a branch, or ``None`` when there is none."""
    line = git(
        repository, "for-each-ref", "--format=%(objectname)", f"refs/heads/{branch}"
    )
    return line or None
