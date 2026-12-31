"""Run commands in containers, each of which sees one folder.

What a command is made of is handed on as one argument. No shell of this machine reads
it.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import os
import posixpath
import sys
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, cast
from uuid import uuid4

from benethos_officina_worker.shared.networks import make_network, remove_network
from benethos_officina_worker.shared.runtime import (
    LEEWAY,
    MOST_READ,
    Call,
    ContainerError,
    docker,
    failed,
    limited,
    run_program,
    state_of,
)

__all__ = ["INSIDE", "Box", "ContainerError", "Containers", "Ended"]

# Where the folder lies inside of a container.
INSIDE = "/workplace"
_LIMITS = (
    *("--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,size=256m"),
    *("--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
    *("--memory", "1g", "--memory-swap", "1g", "--pids-limit", "256"),
    # Docker refuses more processors than the machine has.
    *("--cpus", str(min(os.cpu_count() or 1, 4))),
    # The work of a copy crosses as one file, so this is the most that comes back.
    *("--ulimit", "fsize=2000000000"),
    # A program that crashes would leave a file in the copy otherwise.
    *("--ulimit", "core=0"),
)
# Docker hands its settings for a proxy on to every container. They can hold a
# password.
_PROXIES = ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "ALL_PROXY", "NO_PROXY")
# How long the image may take to say what it holds.
_ASK_WITHIN = 30.0
# How long a program may take for a file that is handed to it.
_ASK_ABOUT_WITHIN = 120.0
# How long a command may take that the worker itself runs.
_OWN_WITHIN = 600.0
# How much such a command may write, in bytes: to the worker, and into a file.
_MOST_SAID = 50_000_000
_MOST_PACKED = 2_000_000_000
_ATTEMPTS = 50
# After it was seen so often in a row, nobody is about to start a container any more.
_NEVER_STARTED = 20

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Box:
    """A container and the folder of this machine that it sees."""

    name: str
    folder: Path
    network: bool = False
    # The folder in it where a program begins. Without one it is the folder itself.
    begins: str = ""
    # The folder in it where a program keeps what it needs again. Without one that is
    # ``/tmp``.
    keeps: str = ""

    @property
    def begins_at(self) -> str:
        """Return the place inside of the container where a program begins."""
        return posixpath.join(INSIDE, self.begins)

    @property
    def keeps_at(self) -> str:
        """Return the place inside of the container where a program keeps things."""
        return posixpath.join(INSIDE, self.keeps) if self.keeps else "/tmp"

    @property
    def variables(self) -> dict[str, str]:
        """Return what leads the programs of a command to the folder for such things.

        ``/tmp`` is small. No program that lies there runs, and no compiled part of a
        package is loaded from there.
        """
        if not self.keeps:
            return {}
        return {
            # The caches of uv, of pip and of other programs.
            "XDG_CACHE_HOME": self.keeps_at,
            "TMPDIR": self.keeps_at,
            # The packages that pip installs without an environment.
            "PYTHONUSERBASE": posixpath.join(self.keeps_at, "python"),
        }

    @property
    def full_name(self) -> str:
        return f"{self.name}-network" if self.network else self.name


@dataclass(frozen=True)
class Ended:
    """What came out of a command."""

    code: int
    output: str
    # Whether it reached the time limit.
    too_long: bool = False
    # Whether it wrote so much that the rest was not read.
    too_much: bool = False
    # Whether the sandbox took no command any more and was removed. The next command
    # starts a new one.
    was_full: bool = False


# A pipe ends with the code of its last part that failed. Otherwise tests that fail
# would look well in front of ``tail``. A command can begin with a dash.
_SHELL = ("sh", "-o", "pipefail", "-c", "--")
# The variable that marks a command. All that the command starts inherits it.
_MARK = "COMMAND_ID"
# Ends each process with the mark ``$1``. One of them can start another one meanwhile,
# so it looks again until none is left.
_END_MARKED = """
found=1
while [ "$found" ]; do
    found=
    for one in /proc/[0-9]*; do
        if grep -qsF "$1" "$one/environ"; then
            found=1
            kill -KILL "${one#/proc/}" 2>/dev/null
        fi
    done
done
"""
# How long that may take, in seconds. A worker that is stopped waits for it.
_END_WITHIN = 5.0


class Containers:
    """The containers that are made from one image."""

    def __init__(self, image: str) -> None:
        self._image = image

    def look(self) -> None:
        """Raise ``ContainerError`` when no command can run on this machine."""
        _user()
        if docker("image", "inspect", "--format", "found", self._image).returncode:
            raise ContainerError(f"There is no image {self._image} on this machine.")

    def image_id(self) -> str:
        """Return which image the name means now. A build gives the name to another."""
        done = docker("image", "inspect", "--format", "{{.Id}}", self._image)
        if done.returncode:
            raise failed(f"There is no image {self._image} on this machine", done)
        return done.stdout.strip()

    def ask(self, image_id: str, *arguments: str) -> str:
        """Run a program of the worker in a container of its own.

        That container sees no folder and no network, and it is gone afterwards.
        """
        done = docker("run", *_alone(image_id, _ASK_WITHIN), *arguments)
        if done.returncode:
            raise failed("The image of the sandbox gave no answer", done)
        return done.stdout

    def ask_about(self, content: bytes, *arguments: str) -> tuple[int, bytes]:
        """Hand a file to a program of the worker in a container of its own.

        Return the exit code and what the program wrote. That container sees no folder
        and no network, and it is gone afterwards. So a file that takes over the program
        reaches nothing.
        """
        name = f"officina-{uuid4().hex}"
        alone = _alone(self._image, _ASK_ABOUT_WITHIN)
        words = ("run", "--interactive", "--name", name, *alone, *arguments)
        written = io.BytesIO()
        with tempfile.TemporaryFile() as file:
            file.write(content)
            file.seek(0)
            try:
                code = run_program(
                    words, written, MOST_READ, _ASK_ABOUT_WITHIN, source=file
                )
            except ContainerError:
                # The container does not end with the call.
                docker("rm", "--force", name)
                raise
        return code, written.getvalue()

    def fetch(
        self, target: IO[bytes], most_bytes: int, within: float, *arguments: str
    ) -> int:
        """Run a program of the worker that fetches something from the network.

        What it writes goes into ``target``. Return its exit code. The container sees no
        folder of this machine and no other container, and it is gone afterwards. Raise
        ``ContainerError`` when it does not end or writes more than ``most_bytes``.
        """
        name = f"officina-{uuid4().hex}"
        make_network(name)
        words = ("run", "--name", name, *_alone(self._image, within, name), *arguments)
        try:
            return run_program(words, target, most_bytes, within)
        finally:
            try:
                docker("rm", "--force", name)
            finally:
                remove_network(name)

    async def command(self, box: Box, command: str, within: float) -> Ended:
        """Run a shell command for at most ``within`` seconds.

        When the caller is cancelled, the command ends, and so does what it started.
        """
        call, mark = Call(), f"{_MARK}={uuid4().hex}"
        try:
            return await asyncio.to_thread(
                self._command, box, command, within, call, mark
            )
        except asyncio.CancelledError:
            call.end()
            await asyncio.to_thread(self._end_marked, box, mark)
            raise

    def _end_marked(self, box: Box, mark: str) -> None:
        """End a command in its container. To end the call does not do so."""
        program = (*limited(_END_WITHIN), "sh", "-c", _END_MARKED, "sh", mark)
        try:
            docker("exec", box.full_name, *program, within=2 * _END_WITHIN)
        except ContainerError as error:
            _log.warning("A command can run on until its time is over. %s", error)

    def _command(
        self, box: Box, command: str, within: float, call: Call, mark: str
    ) -> Ended:
        self.start(box)
        begin = time.monotonic()
        code, output, too_much = call.read(
            [
                *("exec", "--workdir", box.begins_at, *_set(box.variables)),
                *("--env", mark),
                *(box.full_name, *limited(within), *_SHELL, command),
            ],
            within + LEEWAY,
        )
        too_long = not too_much and time.monotonic() - begin >= within and code != 0
        was_full = code != 0 and self._remove_when_full(box)
        return Ended(code, output, too_long, too_much, was_full)

    def _remove_when_full(self, box: Box) -> bool:
        """Remove a container that takes no command any more. Say whether it was one.

        What a command left running can hold every process or the whole memory. Nobody
        inside can end it then.
        """
        # A pipe needs a few processes, as most commands do.
        words = (box.full_name, *limited(_ASK_WITHIN), *_SHELL, "true | true")
        if docker("exec", *words).returncode == 0:
            return False
        docker("rm", "--force", box.full_name)
        return True

    def run(
        self,
        box: Box,
        *arguments: str,
        variables: Mapping[str, str] | None = None,
        source: Path | None = None,
        target: Path | None = None,
        given: bytes | None = None,
    ) -> str:
        """Run a program of the worker and return its output.

        It reads the file ``source`` or the bytes ``given``. It writes to ``target``
        when there is one. A program that an agent left running can write into the same
        output, so the worker reads it up to a limit. Raise ``ContainerError`` above it.
        """
        self.start(box)
        settings = _set(variables or {})
        place = f"--workdir={box.begins_at}"
        words = ("exec", "--interactive", place, *settings, box.full_name)
        with (
            (source or Path(os.devnull)).open("rb") as read,
            target.open("wb") if target else io.BytesIO() as written,
        ):
            most = _MOST_PACKED if target else _MOST_SAID
            code = run_program(
                (*words, *limited(_OWN_WITHIN), *arguments),
                written,
                most,
                _OWN_WITHIN,
                source=read,
                given=given,
            )
            said = b"" if target else cast(io.BytesIO, written).getvalue()
        if code:
            raise ContainerError(f"{arguments[0]} ended with {code}.")
        return said.decode(errors="replace").strip()

    def start(self, box: Box) -> None:
        """Start the container of a box, unless it runs already.

        Several workers can want the same one at the same time.
        """
        created = 0
        for _ in range(_ATTEMPTS):
            state = state_of(box.full_name)
            if state == "running":
                return
            created = created + 1 if state == "created" else 0
            if created == _NEVER_STARTED:
                # Whoever made it was lost before it was started.
                docker("rm", "--force", box.full_name)
            elif state in {"exited", "dead"}:
                docker("rm", box.full_name)
            elif state is None and self._started(box):
                return
            time.sleep(0.1)
        raise ContainerError("The sandbox does not start.")

    def _started(self, box: Box) -> bool:
        """Start a container. Return ``False`` when another worker was faster."""
        if box.network:
            make_network(box.full_name)
        done = docker(
            *("run", "--detach", "--rm", "--init", "--pull", "never"),
            *("--name", box.full_name, "--label", "officina=sandbox"),
            *("--network", box.full_name if box.network else "none"),
            *_inside(),
            *("--mount", _mount(box.folder), "--workdir", INSIDE),
            *("--entrypoint", "sleep", self._image, "infinity"),
        )
        if done.returncode == 0:
            return True
        if "already in use" in done.stderr:
            return False
        docker("rm", "--force", box.full_name)
        raise failed("No container could be started", done)

    def remove(self, name: str) -> None:
        """Remove both containers of a name and the network, if they are there."""
        for network in (False, True):
            full_name = Box(name, Path(), network).full_name
            for _ in range(_ATTEMPTS):
                if state_of(full_name) is None:
                    break
                # What still runs in it ends with it.
                docker("rm", "--force", full_name)
            else:
                raise ContainerError("A container could not be removed.")
            if network:
                remove_network(full_name)


def _inside() -> tuple[str, ...]:
    """Return what holds for every container."""
    return (
        *_LIMITS,
        *("--user", _user(), "--env", "HOME=/tmp"),
        *_set(dict.fromkeys((*_PROXIES, *map(str.lower, _PROXIES)), "")),
    )


def _alone(image: str, within: float, network: str = "none") -> tuple[str, ...]:
    """Return the words for one program in a container that sees no folder."""
    return (
        *("--rm", "--init", "--pull", "never", "--label", "officina=sandbox"),
        # Docker would keep what the program writes in a file on this machine.
        *("--network", network, "--log-driver", "none"),
        *_inside(),
        *("--entrypoint", "timeout", image, *limited(within)[1:]),
    )


def _set(variables: Mapping[str, str]) -> list[str]:
    """Return the words that set variables inside of a container."""
    return [f"--env={name}={value}" for name, value in variables.items()]


def _user() -> str:
    """Return the user of the worker. What a command writes then belongs to it."""
    if sys.platform == "win32":
        raise ContainerError("Commands run only on Linux.")
    else:
        if os.getuid() == 0:
            raise ContainerError("A worker that runs as root runs no commands.")
        return f"{os.getuid()}:{os.getgid()}"


def _mount(folder: Path) -> str:
    """Name the one folder that a container sees."""
    # Docker reads this as a line of a table. A path can hold a comma.
    line = io.StringIO()
    csv.writer(line, lineterminator="").writerow(
        ["type=bind", f"source={folder.resolve()}", f"target={INSIDE}"]
    )
    return line.getvalue()
