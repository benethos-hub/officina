"""Run commands in containers, each of which sees one folder.

This is the only module that calls the container runtime, which is Docker.
Another runtime or a sandbox can take its place here. What a command is made of
is handed on as one argument. No shell of this machine reads it.
"""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import os
import posixpath
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, cast
from uuid import uuid4

# Where the folder lies inside of a container.
INSIDE = "/workplace"
_LIMITS = (
    *("--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,size=256m"),
    *("--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
    *("--memory", "1g", "--memory-swap", "1g", "--pids-limit", "256"),
)
# Docker hands its settings for a proxy on to every container. They can hold a
# password.
_PROXIES = ("HTTP_PROXY", "HTTPS_PROXY", "FTP_PROXY", "ALL_PROXY", "NO_PROXY")
# What Docker needs of the environment of the worker. The rest holds its
# credentials.
_PASSED_ON = ("PATH", "HOME", "XDG_RUNTIME_DIR")

# How long a call of the runtime may take that runs no command, in seconds.
_CALL_WITHIN = 60.0
# How long the image may take to say what it holds.
_ASK_WITHIN = 30.0
# How long a program may take for a file that is handed to it.
_ASK_ABOUT_WITHIN = 120.0
# How long a command may take that the worker itself runs.
_OWN_WITHIN = 600.0
# How much longer the runtime gets than the command.
_LEEWAY = 15.0
# The parts of an output that are kept, in bytes. A test says at its end what
# came out, so the end is the longer one.
_HEAD, _TAIL = 4_000, 10_000
# After so many bytes the output is not read any further.
_MOST_READ = 10_000_000
_ATTEMPTS = 50

_log = logging.getLogger(__name__)


class ContainerError(Exception):
    """The container runtime did not do what it was asked. The text says why."""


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


# A pipe ends with the code of its last part that failed. Otherwise tests that fail
# would look well in front of ``tail``. A command can begin with a dash.
_SHELL = ("sh", "-o", "pipefail", "-c", "--")


class Containers:
    """The containers that are made from one image."""

    def __init__(self, image: str) -> None:
        self._image = image

    def look(self) -> None:
        """Raise ``ContainerError`` when no command can run on this machine."""
        _user()
        if _docker("image", "inspect", "--format", "found", self._image).returncode:
            raise ContainerError(f"There is no image {self._image} on this machine.")

    def image_id(self) -> str:
        """Return which image the name means now. A build gives the name to another."""
        done = _docker("image", "inspect", "--format", "{{.Id}}", self._image)
        if done.returncode:
            raise _failed(f"There is no image {self._image} on this machine", done)
        return done.stdout.strip()

    def ask(self, image_id: str, *arguments: str) -> str:
        """Run a program of the worker in a container of its own.

        That container sees no folder and no network, and it is gone afterwards.
        """
        done = _docker("run", *_alone(image_id, _ASK_WITHIN), *arguments)
        if done.returncode:
            raise _failed("The image for commands gave no answer", done)
        return done.stdout

    def ask_about(self, content: bytes, *arguments: str) -> tuple[int, bytes]:
        """Hand a file to a program of the worker in a container of its own.

        Return the exit code and what the program wrote. That container sees no folder
        and no network, and it is gone afterwards. So a file that takes over the program
        reaches nothing.
        """
        name = f"officina-{uuid4().hex}"
        words = ("--name", name, *_alone(self._image, _ASK_ABOUT_WITHIN), *arguments)
        written = io.BytesIO()
        with tempfile.TemporaryFile() as file:
            file.write(content)
            file.seek(0)
            try:
                code = _run_alone(words, file, written, _MOST_READ, _ASK_ABOUT_WITHIN)
            except ContainerError:
                # The container does not end with the call.
                _docker("rm", "--force", name)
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
        made = _docker("network", "create", name)
        if made.returncode:
            raise _failed("No network could be made", made)
        words = ("--name", name, *_alone(self._image, within, name), *arguments)
        try:
            return _run_alone(words, None, target, most_bytes, within)
        finally:
            _docker("rm", "--force", name)
            _docker("network", "rm", name)

    async def command(self, box: Box, command: str, within: float) -> Ended:
        """Run a shell command for at most ``within`` seconds.

        When the caller is cancelled it does not wait any longer. The command can
        then run on until its time is over.
        """
        call = _Call()
        try:
            return await asyncio.to_thread(self._command, box, command, within, call)
        except asyncio.CancelledError:
            call.end()
            raise

    def _command(self, box: Box, command: str, within: float, call: _Call) -> Ended:
        self.start(box)
        begin = time.monotonic()
        code, output, too_much = call.read(
            [
                *("exec", "--workdir", box.begins_at, *_set(box.variables)),
                *(box.full_name, *_limited(within), *_SHELL, command),
            ],
            within + _LEEWAY,
        )
        too_long = not too_much and time.monotonic() - begin >= within and code != 0
        return Ended(code, output, too_long, too_much)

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
        when there is one. What it says about an error is not read, since a repository
        can bring it to say anything.
        """
        self.start(box)
        settings = _set(variables or {})
        place = f"--workdir={box.begins_at}"
        words = ["docker", "exec", "--interactive", place, *settings, box.full_name]
        with (
            (source or Path(os.devnull)).open("rb") as read,
            target.open("wb") if target else io.BytesIO() as written,
        ):
            try:
                done = subprocess.run(
                    [*words, *_limited(_OWN_WITHIN), *arguments],
                    env=_environment(),
                    # A secret goes this way. A list of processes shows arguments.
                    stdin=read if given is None else None,
                    input=given,
                    stdout=written if target else subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=_OWN_WITHIN + _LEEWAY,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                name = type(error).__name__
                raise ContainerError(f"Docker did not answer ({name}).") from None
        if done.returncode:
            raise ContainerError(f"{arguments[0]} ended with {done.returncode}.")
        return (done.stdout or b"").decode(errors="replace").strip()

    def start(self, box: Box) -> None:
        """Start the container of a box, unless it runs already.

        Several workers can want the same one at the same time.
        """
        for _ in range(_ATTEMPTS):
            state = _state(box.full_name)
            if state == "running":
                return
            if state in {"exited", "dead"}:
                _docker("rm", box.full_name)
            elif state is None and self._started(box):
                return
            time.sleep(0.1)
        raise ContainerError("The container for the commands does not start.")

    def _started(self, box: Box) -> bool:
        """Start a container. Return ``False`` when another worker was faster."""
        if box.network:
            # A network of its own, so that it reaches no other container.
            made = _docker("network", "create", box.full_name)
            if made.returncode and "already exists" not in made.stderr:
                raise _failed("No network could be made", made)
        done = _docker(
            *("run", "--detach", "--rm", "--init", "--pull", "never"),
            *("--name", box.full_name, "--label", "officina=commands"),
            *("--network", box.full_name if box.network else "none"),
            *_inside(),
            *("--mount", _mount(box.folder), "--workdir", INSIDE),
            *("--entrypoint", "sleep", self._image, "infinity"),
        )
        if done.returncode == 0:
            return True
        if "already in use" in done.stderr:
            return False
        _docker("rm", "--force", box.full_name)
        raise _failed("No container could be started", done)

    def remove(self, name: str) -> None:
        """Remove both containers of a name and the network, if they are there."""
        for network in (False, True):
            full_name = Box(name, Path(), network).full_name
            for _ in range(_ATTEMPTS):
                if _state(full_name) is None:
                    break
                # What still runs in it ends with it.
                _docker("rm", "--force", full_name)
            else:
                raise ContainerError("A container could not be removed.")
            if network:
                _docker("network", "rm", full_name)


class _Call:
    """One call of the runtime whose output is read while it runs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ended = False
        self._process: subprocess.Popen[bytes] | None = None

    def end(self) -> None:
        """End the call, also one that has not begun yet."""
        with self._lock:
            self._ended = True
            if self._process is not None:
                self._process.kill()

    def read(self, arguments: list[str], within: float) -> tuple[int, str, bool]:
        """Return the exit code, the output and whether a part was not read."""
        with self._lock:
            if self._ended:
                raise ContainerError("The call was ended.")
            try:
                self._process = process = subprocess.Popen(
                    ["docker", *arguments],
                    env=_environment(),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
            except OSError:
                raise ContainerError("The command docker does not run.") from None
        timer = threading.Timer(within, self.end)
        timer.start()
        head, tail, count = b"", b"", 0
        with process, cast(IO[bytes], process.stdout) as output:
            while count <= _MOST_READ and (part := os.read(output.fileno(), 65536)):
                count += len(part)
                room = _HEAD - len(head)
                head += part[:room]
                tail = (tail + part[room:])[-_TAIL:]
            if count > _MOST_READ:
                self.end()
        timer.cancel()
        left_out = count - len(head) - len(tail)
        note = f"\n[{left_out} bytes are left out here]\n" if left_out else ""
        # A character can lie across the end of the first part.
        parts = (head, note.encode(), tail)
        text = b"".join(parts).decode(errors="replace")
        return process.returncode, text, count > _MOST_READ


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
        *("--rm", "--init", "--pull", "never", "--label", "officina=commands"),
        # Docker would keep what the program writes in a file on this machine.
        *("--network", network, "--log-driver", "none"),
        *_inside(),
        *("--entrypoint", "timeout", image, *_limited(within)[1:]),
    )


def _run_alone(
    words: tuple[str, ...],
    source: IO[bytes] | None,
    target: IO[bytes],
    most_bytes: int,
    within: float,
) -> int:
    """Run one program with ``docker run`` and return its exit code.

    What it writes goes into ``target``. What it says about an error is not read, since
    a file or another machine can bring it to say anything.
    """
    try:
        process = subprocess.Popen(
            ["docker", "run", *(("--interactive",) if source else ()), *words],
            env=_environment(),
            stdin=source or subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        raise ContainerError("The command docker does not run.") from None
    timer = threading.Timer(within + _LEEWAY, process.kill)
    timer.start()
    left = most_bytes
    with process, cast(IO[bytes], process.stdout) as output:
        while left >= 0 and (part := output.read(min(1 << 20, left + 1))):
            target.write(part)
            left -= len(part)
        if left < 0:
            process.kill()
    timer.cancel()
    if left < 0 or process.returncode < 0:
        raise ContainerError("The program wrote too much or did not come to an end.")
    return process.returncode


def _set(variables: Mapping[str, str]) -> list[str]:
    """Return the words that set variables inside of a container."""
    return [f"--env={name}={value}" for name, value in variables.items()]


def _limited(within: float) -> tuple[str, ...]:
    """Return the words that end a program inside of the container.

    To end the call of the runtime does not end what runs inside.
    """
    return ("timeout", "--kill-after=2", str(within))


def _docker(*arguments: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *arguments],
            env=_environment(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=_CALL_WITHIN,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        name = type(error).__name__
        raise ContainerError(f"Docker did not answer ({name}).") from None


def _state(name: str) -> str | None:
    """Return the state of a container, or ``None`` when there is none."""
    done = _docker("container", "inspect", "--format", "{{.State.Status}}", name)
    if done.returncode == 0:
        return done.stdout.strip()
    if "no such container" in done.stderr.lower():
        return None
    raise _failed("Docker did not answer", done)


def _failed(what: str, done: subprocess.CompletedProcess[str]) -> ContainerError:
    # The answer can name a folder of this machine, so it stays in the log.
    _log.warning("%s: %s", what, done.stderr.strip())
    return ContainerError(f"{what}.")


def _environment() -> dict[str, str]:
    return {
        name: value
        for name, value in os.environ.items()
        if name in _PASSED_ON or name.startswith("DOCKER_")
    }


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
