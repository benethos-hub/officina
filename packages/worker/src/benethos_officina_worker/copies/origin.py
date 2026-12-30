"""The remote of a project in a working copy, where it has the name ``origin``.

Commands run in the copy. So all of this happens in their container, and nothing here
trusts what stands in the copy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from benethos_officina_worker.copies.git import InContainer
from benethos_officina_worker.shared.containers import Box, Containers
from benethos_officina_worker.shared.signing_in import SignIn

# The file with the credential. The settings of the copy include it.
SETTINGS = "officina-remote"
_FILE = f".git/{SETTINGS}"
# Git writes down here what a push changed.
_LOGS = ".git/logs/refs/remotes/origin"
_LOOK = f"cd {_LOGS} 2>/dev/null && grep -ra 'update by push$' . | tail -c 100000"
_PUSH = re.compile(
    r"\./(?P<branch>[^:\n]+):[0-9a-f]{40,64} (?P<commit>[0-9a-f]{40,64}) .*"
)


@dataclass(frozen=True)
class Push:
    """What the copy says about a push. The remote can say something else."""

    branch: str
    commit: str
    # Tells it from another push of the same commit.
    line: str


class Origin:
    """Lets the commands in a copy work with the remote of the project."""

    def __init__(
        self, containers: Containers, box: Box, address: str, sign_in: SignIn | None
    ) -> None:
        self._containers = containers
        self._box = box
        self._address = address
        self._sign_in = sign_in

    def put_in(self) -> None:
        """Enter the remote and the credential.

        Raise ``GitError`` or ``ContainerError``.
        """
        git = InContainer(self._containers, self._box).git
        for name, value in (
            ("remote.origin.url", self._address),
            ("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"),
        ):
            git("config", "--replace-all", name, value)
        if self._sign_in is None:
            return
        git("config", "--replace-all", "include.path", SETTINGS, f"^{SETTINGS}$")
        write = f"umask 077 && rm -rf {_FILE} && cat > {_FILE}"
        self._containers.run(self._box, "sh", "-c", write, given=self._sign_in.file)

    def take_out(self) -> None:
        """Take the credential out. Raise ``ContainerError``."""
        take_out(self._containers, self._box)

    def pushes(self) -> list[Push]:
        """Return the pushes that the copy knows of, or raise ``ContainerError``."""
        said = self._containers.run(self._box, "sh", "-c", f"{_LOOK}; true")
        return [
            Push(found["branch"], found["commit"], line)
            for line in said.splitlines()
            if (found := _PUSH.fullmatch(line))
        ]


def take_out(containers: Containers, box: Box) -> None:
    """Take the credential out of a copy. One without it stays as it is."""
    containers.run(box, "rm", "-rf", _FILE)
