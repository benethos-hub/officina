"""Look whether the image of the sandbox holds a program or a Python package."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Final, Literal, TypeAlias

from benethos_officina_worker.shared.containers import Containers

Kind: TypeAlias = Literal["program", "package"]

# It runs in the container. The names are its arguments and no part of its text. It
# writes those that are there.
_LOOK: Final = """
import shutil, sys
from importlib import metadata

for word in sys.argv[1:]:
    kind, _, name = word.partition(":")
    if kind == "program":
        there = shutil.which(name) is not None
    else:
        try:
            there = bool(metadata.distribution(name))
        except metadata.PackageNotFoundError:
            there = False
    if there:
        print(word)
"""


class Contents:
    """What the image holds, as far as somebody asked for it.

    Each name is looked for once in an image. A build makes another image under the
    same name, so what was found belongs to the id of the image.
    """

    def __init__(self, containers: Containers) -> None:
        self._containers = containers
        self._known: dict[tuple[str, str], bool] = {}
        self._one_by_one = threading.Lock()

    def lacks(self, kind: Kind, names: Sequence[str]) -> tuple[str, ...]:
        """Return those that are not there. Raise ``ContainerError`` without an answer.

        The names have to pass the pattern of the contract before.
        """
        if not names:
            return ()
        with self._one_by_one:
            image = self._containers.image_id()
            words = {name: f"{kind}:{name}" for name in names}
            new = [one for one in words.values() if (image, one) not in self._known]
            if new:
                answer = self._containers.ask(image, "python3", "-I", "-c", _LOOK, *new)
                there = set(answer.splitlines())
                self._known |= {(image, one): one in there for one in new}
            return tuple(
                name for name, word in words.items() if not self._known[image, word]
            )
