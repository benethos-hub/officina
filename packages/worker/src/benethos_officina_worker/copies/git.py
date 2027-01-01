"""Run Git in a repository, on the machine of the worker or in a container."""

from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from benethos_officina_worker.shared.containers import Box, ContainerError, Containers
from benethos_officina_worker.shared.signing_in import SignIn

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
    # The name of a branch is a path below the repository, and Windows ends a path at
    # 260 characters otherwise.
    *("-c", "core.longPaths=true"),
    # No hook runs, and no program that watches the files.
    *("-c", "core.hooksPath=/dev/null"),
    *("-c", "core.fsmonitor=false"),
    # Nothing here is signed. A command can have asked for it in the copy.
    *("-c", "commit.gpgsign=false"),
    # Nothing goes on in the background after the call.
    *("-c", "gc.auto=0"),
    *("-c", "maintenance.auto=false"),
    # A credential goes to no other address, and a remote that stops to answer
    # holds nobody up.
    *("-c", "http.followRedirects=false"),
    *("-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=60"),
)
# Bring commits in and change nothing but the branches that the call names. A
# repository inside of this one would be fetched from another machine.
FETCH = (
    *("fetch", "--quiet", "--no-tags", "--no-write-fetch-head"),
    "--no-recurse-submodules",
)
# Every object is looked at before it is taken in.
_TAKE = ("-c", "transfer.fsckObjects=true", *FETCH)
# What a file with packed commits begins with. Git takes a file with another beginning
# for something else than commits.
_BUNDLES = (b"# v2 git bundle\n", b"# v3 git bundle\n")

_log = logging.getLogger(__name__)


class GitError(Exception):
    """A call of Git failed. The reason stands in the log of the worker."""

    def __init__(self, what: str, said: str = "") -> None:
        super().__init__(what)
        # What Git and a remote answered. It holds no credential.
        self.said = said

    def is_about(self, *words: str) -> bool:
        """Say whether Git named one of these as the reason."""
        return any(one in self.said for one in words)


class Repository(Protocol):
    """A repository in which Git can be run."""

    def git(self, *arguments: str, target: Path | None = None) -> str:
        """Run Git and return its output, or write it to the file ``target``.

        Raise ``GitError`` when it fails.
        """
        ...

    def take(self, packed: Path, *references: str) -> None:
        """Take commits from a packed file of this machine, or raise ``GitError``."""
        ...


class OnMachine:
    """A repository that no command of an agent has ever touched.

    With ``sign_in`` Git can reach the remote that it is for.
    """

    def __init__(self, folder: Path, sign_in: SignIn | None = None) -> None:
        self._folder = folder
        self._sign_in = sign_in

    def git(
        self,
        *arguments: str,
        target: Path | None = None,
        or_ends_with: int = 0,
        at_most: float = _TIME_LIMIT,
    ) -> str:
        """Do as the protocol says.

        ``or_ends_with`` is a code that is no failure, and ``at_most`` how many seconds
        the call may take.
        """
        done = self._run(arguments, or_ends_with, at_most)
        if target is not None:
            target.write_bytes(done.stdout)
            return ""
        return done.stdout.decode(errors="replace").strip()

    def said_beside(self, *arguments: str) -> str:
        """Run Git and return what it wrote beside its output, or raise ``GitError``.

        The answer of a remote to a push stands there. It holds no credential.
        """
        return self._struck(self._run(arguments).stderr)

    def _struck(self, said: bytes) -> str:
        text = said.decode(errors="replace").strip()
        return text if self._sign_in is None else self._sign_in.strike(text)

    def _run(
        self,
        arguments: Sequence[str],
        or_ends_with: int = 0,
        at_most: float = _TIME_LIMIT,
    ) -> subprocess.CompletedProcess[bytes]:
        try:
            done = subprocess.run(
                ["git", *_ALWAYS, *arguments],
                cwd=self._folder,
                env=_environment() | self._signed_in(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=at_most,
                check=False,
            )
            if done.returncode != or_ends_with:
                done.check_returncode()
        except subprocess.CalledProcessError as error:
            reason = self._struck(error.stderr)
            _log.warning("Git failed with %s: %s", error.returncode, reason)
            raise GitError(arguments[0], reason) from None
        except (OSError, subprocess.TimeoutExpired) as error:
            _log.warning("Git did not run: %s", type(error).__name__)
            raise GitError(arguments[0]) from None
        return done

    @contextmanager
    def objects(self) -> Iterator[Objects]:
        """Open the store of the repository, or raise ``GitError``."""
        try:
            running = subprocess.Popen(
                ["git", *_ALWAYS, "cat-file", "--batch"],
                cwd=self._folder,
                # What is missing in the store is not fetched from anywhere.
                env=_environment() | {"GIT_NO_LAZY_FETCH": "1"},
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            _log.warning("Git did not run: %s", type(error).__name__)
            raise GitError("cat-file") from None
        with running:
            try:
                yield Objects(running)
            finally:
                running.kill()

    def _signed_in(self) -> dict[str, str]:
        """Return the credential as variables. A list of processes shows no value."""
        settings = {} if self._sign_in is None else self._sign_in.settings
        variables = {"GIT_CONFIG_COUNT": str(len(settings))}
        for number, (name, value) in enumerate(settings.items()):
            variables[f"GIT_CONFIG_KEY_{number}"] = name
            variables[f"GIT_CONFIG_VALUE_{number}"] = value
        return variables

    def take(
        self, packed: Path, *references: str, settings: Sequence[str] = ()
    ) -> None:
        """Do as the protocol says. ``settings`` count for this call alone."""
        # The file can come from a sandbox.
        try:
            with packed.open("rb") as file:
                begins = file.read(len(_BUNDLES[0]))
        except OSError:
            raise GitError("fetch") from None
        if begins not in _BUNDLES:
            _log.warning("A file from a copy holds no packed commits.")
            raise GitError("fetch")
        self.git(*settings, *_TAKE, str(packed), *references)


class Objects:
    """The files in the store of a repository, one after another."""

    def __init__(self, running: subprocess.Popen[bytes]) -> None:
        self._running = running

    def read(self, name: str, chunk: int) -> Iterator[bytes]:
        """Return what a file holds, in pieces, or raise ``GitError``.

        The next file can be read when this one was read to its end.
        """
        given, said = self._running.stdin, self._running.stdout
        if given is None or said is None:
            raise GitError("cat-file")
        try:
            given.write(f"{name}\n".encode())
            given.flush()
            head = said.readline().split()
            if len(head) != 3 or head[1] != b"blob":
                raise GitError("cat-file")
            # A line ends behind the file.
            left = int(head[2])
            while left:
                piece = said.read(min(left, chunk))
                if not piece:
                    raise GitError("cat-file")
                left -= len(piece)
                yield piece
            said.read(1)
        except OSError:
            raise GitError("cat-file") from None


def _environment() -> dict[str, str]:
    names = {name: value for name in _PASSED_ON if (value := os.environ.get(name))}
    return names | _SETTINGS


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
        # The container does not see the file. ``/tmp`` could be too small for it.
        inside = f"{self._box.keeps_at}/{uuid4().hex}.bundle"
        try:
            self._run("dd", f"of={inside}", "status=none", source=packed)
            self.git(*_TAKE, inside, *references)
        finally:
            self._run("rm", "-f", inside)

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
