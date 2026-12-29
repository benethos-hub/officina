"""Run Git in a repository, on the machine of the worker or in a container."""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path
from typing import Protocol

from agent_xt_agents.shared.containers import Box, ContainerError, Containers

# The most seconds that one call may take. A large repository takes a while.
_TIME_LIMIT = 600
# What Git needs of the environment of the worker. The rest holds its
# credentials.
_PASSED_ON = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR")
_SETTINGS = {
    # The settings of the person who started the worker do not count. They could
    # sign a commit or run a program.
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
    "LC_ALL": "C",
}
_ALWAYS = (
    # No hook runs, and no program that watches the files.
    *("-c", "core.hooksPath=/dev/null"),
    *("-c", "core.fsmonitor=false"),
    # Nothing goes on in the background after the call.
    *("-c", "gc.auto=0"),
    *("-c", "maintenance.auto=false"),
)
# Bring commits in and change nothing but the branches that the call names. A
# repository inside of this one would be fetched from another machine.
FETCH = (
    *("fetch", "--quiet", "--no-tags", "--no-write-fetch-head"),
    "--no-recurse-submodules",
)
# Every object is looked at before it is taken in.
_TAKE = ("-c", "transfer.fsckObjects=true", *FETCH)
# Where a packed file lies in a container while it is read.
_PACKED = "/tmp/agent-xt.bundle"

_log = logging.getLogger(__name__)


class GitError(Exception):
    """A call of Git failed. The reason stands in the log of the worker."""


class Repository(Protocol):
    """A repository in which Git can be run."""

    def git(self, *arguments: str, target: Path | None = None) -> str:
        """Run Git and return its output, or write it to the file ``target``.

        Raise ``GitError`` when it fails.
        """
        ...

    def take(self, packed: Path, *references: str) -> None:
        """Take commits from a packed file of this machine."""
        ...


class OnMachine:
    """A repository that no command of an agent has ever touched."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def git(self, *arguments: str, target: Path | None = None) -> str:
        environment = {
            name: value for name in _PASSED_ON if (value := os.environ.get(name))
        }
        try:
            done = subprocess.run(
                ["git", *_ALWAYS, *arguments],
                cwd=self._folder,
                env=environment | _SETTINGS,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=_TIME_LIMIT,
                check=True,
            )
            if target is not None:
                target.write_bytes(done.stdout)
                return ""
        except subprocess.CalledProcessError as error:
            reason = error.stderr.decode(errors="replace").strip()
            _log.warning("Git failed with %s: %s", error.returncode, reason)
            raise GitError(arguments[0]) from None
        except (OSError, subprocess.TimeoutExpired) as error:
            _log.warning("Git did not run: %s", type(error).__name__)
            raise GitError(arguments[0]) from None
        return done.stdout.decode(errors="replace").strip()

    def take(self, packed: Path, *references: str) -> None:
        self.git(*_TAKE, str(packed), *references)


class InContainer:
    """A copy in which commands ran, or can run at the same time.

    They can leave a hook or a setting of Git behind that names a program. So Git
    runs where the commands run.
    """

    def __init__(self, containers: Containers, box: Box) -> None:
        self._containers = containers
        self._box = box

    def git(self, *arguments: str, target: Path | None = None) -> str:
        return self._run("git", *_ALWAYS, *arguments, target=target)

    def take(self, packed: Path, *references: str) -> None:
        try:
            # The container does not see the file.
            self._run("dd", f"of={_PACKED}", "status=none", source=packed)
            self.git(*_TAKE, _PACKED, *references)
        finally:
            self._run("rm", "-f", _PACKED)

    def _run(
        self, *arguments: str, source: Path | None = None, target: Path | None = None
    ) -> str:
        try:
            return self._containers.run(
                self._box, *arguments, variables=_SETTINGS, source=source, target=target
            )
        except (ContainerError, OSError) as error:
            _log.warning("Git failed in a container: %s", error)
            raise GitError(arguments[0]) from None
