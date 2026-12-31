"""Have a picture or a document made ready in a container."""

from __future__ import annotations

import asyncio
import hashlib
import zipfile
from functools import cache
from importlib.resources import files
from io import BytesIO
from typing import Final

from pydantic import TypeAdapter, ValidationError

from benethos_officina_worker.reading import program
from benethos_officina_worker.reading.program.answers import Answer, Reason, Refused
from benethos_officina_worker.shared.containers import ContainerError, Containers

# How many pictures an agent gets. Each request to its model holds all of them. A
# provider or a gateway can have a limit of its own, so this is the one place for it.
MOST_PICTURES: Final = 20
# How many files are kept ready. An agent reads a long document in parts, and it gets
# its pictures again with each turn.
_MOST_KEPT: Final = MOST_PICTURES
# It runs in the container. The program stands in front of the file.
_LOADER: Final = f"""
import sys

with open("/tmp/program.zip", "wb") as file:
    file.write(sys.stdin.buffer.read(int(sys.argv[1])))
sys.path.insert(0, "/tmp/program.zip")
from {program.__name__}.main import main

main()
"""
# The code of a program that had to be ended, for its time or for its memory.
_ENDED: Final = (124, 137)
# From this code on a signal ended the program. A library broke down over the file.
_BY_SIGNAL: Final = 128
_ANSWERS: Final[TypeAdapter[Answer]] = TypeAdapter(Answer)

BY_COMMAND: Final = (
    "An agent with a workplace can fetch the file and work on it with a command."
)
# For a file that lies where an agent works.
BY_COMMAND_THERE: Final = "An agent that runs commands can work on it with one."
# What an agent is told, after the name of the file. In place of ``{else}`` stands what
# else can be done.
SENTENCES: Final[dict[Reason, str]] = {
    "unknown": (
        "is of a kind that is not read here. These are read: text in UTF-8, PDF, Word"
        " (.docx) and Excel (.xlsx). An older .doc or .xls is not. {else}"
    ),
    "broken": "cannot be read. The file is damaged.",
    "password": "has a password. Ask for a copy without one.",
    "scan": (
        "holds no text. Its pages are pictures, such as those of a scanner. Ask for the"
        " text or for a document that has one."
    ),
    "too_large": "is too large to be read here. {else}",
    "library": "cannot be read here. This worker lacks what opens such a file.",
}


class Reader:
    """Makes files ready for an agent. The worker itself opens none of them."""

    def __init__(self, containers: Containers) -> None:
        self._containers = containers
        # A container can take a lot of memory. So can what is kept.
        self._one_by_one = asyncio.Lock()
        self._kept: dict[bytes, tuple[Answer, bytes]] = {}

    async def prepared(self, content: bytes) -> tuple[Answer, bytes]:
        """Return what is to be said about a file, and what an agent gets of it.

        Raise ``ContainerError`` when the program does not run on this machine.
        """
        name = hashlib.sha256(content).digest()
        # A file that is kept does not wait until another one was opened.
        if name in self._kept:
            return self._kept[name]
        async with self._one_by_one:
            if name in self._kept:
                return self._kept[name]
            answer, data = await asyncio.to_thread(self._prepared, content)
            # Another image can open what this one refused.
            if not isinstance(answer, Refused):
                self._kept[name] = answer, data
            if len(self._kept) > _MOST_KEPT:
                del self._kept[next(iter(self._kept))]
            return answer, data

    def _prepared(self, content: bytes) -> tuple[Answer, bytes]:
        packed = _packed()
        code, written = self._containers.ask_about(
            packed + content, "python3", "-I", "-c", _LOADER, str(len(packed))
        )
        if code in _ENDED:
            return Refused("too_large"), b""
        if code > _BY_SIGNAL:
            return Refused("broken"), b""
        line, _, data = written.partition(b"\n")
        try:
            return _ANSWERS.validate_json(line), data
        except ValidationError:
            raise ContainerError(
                f"The program for a file gave no answer. It ended with {code}."
            ) from None


@cache
def _packed() -> bytes:
    """Return the program as an archive from which Python can load it."""
    archive = BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as file:
        for module in files(program).iterdir():
            if module.name.endswith(".py"):
                place = program.__name__.replace(".", "/")
                file.writestr(f"{place}/{module.name}", module.read_bytes())
    return archive.getvalue()
