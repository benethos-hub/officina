"""Call the container runtime, which is Docker.

This is the only module that starts the program ``docker``. Another runtime can take its
place here and in ``containers``. No shell of this machine reads what a call is made of.
"""

from __future__ import annotations

import logging
import os
import subprocess
import threading
from collections.abc import Sequence
from contextlib import suppress
from typing import IO, cast

# What Docker needs of the environment of the worker. The rest holds its
# credentials.
_PASSED_ON = ("PATH", "HOME", "XDG_RUNTIME_DIR")

# How long a call of the runtime may take that runs no command, in seconds.
_CALL_WITHIN = 60.0
# How much longer the runtime gets than the command.
LEEWAY = 15.0
# The parts of an output that are kept, in bytes. A test says at its end what
# came out, so the end is the longer one.
_HEAD, _TAIL = 4_000, 10_000
# After so many bytes the output is not read any further.
MOST_READ = 10_000_000

_log = logging.getLogger(__name__)


class ContainerError(Exception):
    """The container runtime did not do what it was asked. The text says why."""


class Call:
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
                    env=environment(),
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
            while count <= MOST_READ and (part := os.read(output.fileno(), 65536)):
                count += len(part)
                room = _HEAD - len(head)
                head += part[:room]
                tail = (tail + part[room:])[-_TAIL:]
            if count > MOST_READ:
                self.end()
        timer.cancel()
        left_out = count - len(head) - len(tail)
        note = f"\n[{left_out} bytes are left out here]\n" if left_out else ""
        # A character can lie across the end of the first part.
        parts = (head, note.encode(), tail)
        text = b"".join(parts).decode(errors="replace")
        return process.returncode, text, count > MOST_READ


def run_program(
    words: Sequence[str],
    target: IO[bytes],
    most_bytes: int,
    within: float,
    *,
    source: IO[bytes] | None = None,
    given: bytes | None = None,
) -> int:
    """Run one program of the worker in a container and return its exit code.

    It reads the file ``source`` or the few bytes ``given``. What it writes goes into
    ``target``. What it says about an error is not read, since a file or another machine
    can bring it to say anything. Raise ``ContainerError`` when it does not end or
    when it writes more than ``most_bytes``.
    """
    try:
        process = subprocess.Popen(
            ["docker", *words],
            env=environment(),
            stdin=subprocess.PIPE
            if given is not None
            else source or subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        raise ContainerError("The command docker does not run.") from None
    timer = threading.Timer(within + LEEWAY, process.kill)
    timer.start()
    left = most_bytes
    with process, cast(IO[bytes], process.stdout) as output:
        if given is not None:
            # A secret goes this way. A list of processes shows arguments.
            with suppress(OSError), cast(IO[bytes], process.stdin) as asked:
                asked.write(given)
        while left >= 0 and (part := output.read(min(1 << 20, left + 1))):
            target.write(part)
            left -= len(part)
        if left < 0:
            process.kill()
    timer.cancel()
    if left < 0 or process.returncode < 0:
        raise ContainerError("The program wrote too much or did not come to an end.")
    return process.returncode


def limited(within: float) -> tuple[str, ...]:
    """Return the words that end a program inside of the container.

    To end the call of the runtime does not end what runs inside.
    """
    return ("timeout", "--kill-after=2", str(within))


def docker(
    *arguments: str, within: float = _CALL_WITHIN
) -> subprocess.CompletedProcess[str]:
    """Make one short call. Raise ``ContainerError`` when Docker does not answer."""
    try:
        return subprocess.run(
            ["docker", *arguments],
            env=environment(),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=within,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        name = type(error).__name__
        raise ContainerError(f"Docker did not answer ({name}).") from None


def state_of(name: str) -> str | None:
    """Return the state of a container, or ``None`` when there is none."""
    done = docker("container", "inspect", "--format", "{{.State.Status}}", name)
    if done.returncode == 0:
        return done.stdout.strip()
    if "no such container" in done.stderr.lower():
        return None
    raise failed("Docker did not answer", done)


def failed(what: str, done: subprocess.CompletedProcess[str]) -> ContainerError:
    """Return the error for a call that was refused."""
    # The answer can name a folder of this machine, so it stays in the log.
    _log.warning("%s: %s", what, done.stderr.strip())
    return ContainerError(f"{what}.")


def environment() -> dict[str, str]:
    """Return what a call gets of the environment of the worker."""
    return {
        name: value
        for name, value in os.environ.items()
        if name in _PASSED_ON or name.startswith("DOCKER_")
    }
