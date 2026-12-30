"""Find the branches in a working copy that agents below its owner left there."""

from __future__ import annotations

import re
from uuid import UUID

from benethos_officina_worker.copies.branches import branch_of, folder_of
from benethos_officina_worker.copies.git import Repository


def not_held(
    copy: Repository, run_id: UUID, owner: UUID, by: str | None = "HEAD"
) -> dict[str, str]:
    """Return the branches from below that a commit of a copy does not hold.

    Each name comes with the last commit of the branch. Without ``by`` all of them are
    returned. A command of the agent can make branches in its copy too, so only a name
    that the worker gives counts.
    """
    folder = folder_of(run_id)
    lines = copy.git(
        *("for-each-ref", "--format=%(refname:lstrip=2) %(objectname)"),
        *(() if by is None else (f"--no-merged={by}",)),
        f"refs/heads/{folder}/",
    )
    found = dict(line.split(" ") for line in lines.splitlines())
    from_below = re.compile(rf"{folder}/[0-9a-f]{{8}}(-[0-9]+)?")
    own = branch_of(run_id, owner)
    return {
        name: commit
        for name, commit in found.items()
        if name != own and from_below.fullmatch(name)
    }
