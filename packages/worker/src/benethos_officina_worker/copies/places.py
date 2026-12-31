"""Find the folder of a workplace, and what its commands and its Git run in."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import InContainer, OnMachine, Repository
from benethos_officina_worker.copies.notes import (
    any_made_from,
    read_note,
    write_note,
)
from benethos_officina_worker.shared.containers import Box, Containers
from benethos_officina_worker.shared.parts import CACHE, WORKING_COPY, Parts


def container_of(owner: UUID) -> str:
    """Return the name of the sandbox of a workplace."""
    return f"officina-{owner.hex}"


def box_of(
    owner: UUID, folder: Path, begins: str = WORKING_COPY, *, network: bool = False
) -> Box:
    """Return the sandbox of a workplace and the part in which programs begin."""
    return Box(container_of(owner), folder, network, begins, keeps=CACHE)


class Places:
    """The workplaces below one folder, each known by its owner.

    The workers of one machine share the folder. Without ``containers`` no command
    runs in a workplace.
    """

    def __init__(self, folder: Path | None, containers: Containers | None) -> None:
        self._folder = folder
        self.containers = containers

    @property
    def below(self) -> Path:
        """The folder in which they lie. Raise ``CopyError`` when there is none."""
        if self._folder is None:
            raise CopyError("This worker has no folder for workplaces.")
        return self._folder

    def of(self, owner: UUID) -> Path:
        """Return the folder of a workplace, also when it is not there."""
        return self.below / str(owner)

    def with_containers(self) -> Containers:
        """Return what commands run in, or raise ``CopyError``."""
        if self.containers is None:
            raise CopyError("This worker cannot start a sandbox.")
        return self.containers

    def for_commands(self, owner: UUID) -> Path:
        """Note that commands run in a workplace and return its folder."""
        folder = self.of(owner)
        try:
            note = read_note(folder)
            if not note.container:
                write_note(folder, note.model_copy(update={"container": True}))
        except (OSError, ValueError):
            raise CopyError("The workplace is closed.") from None
        # Whoever closes the workplace renames it first and then reads the note.
        if not folder.is_dir():
            raise CopyError("The workplace is closed.")
        return folder

    def had_commands(self, owner: UUID) -> bool:
        """Say whether the note of a workplace says that commands ran in it."""
        try:
            return read_note(self.of(owner)).container
        except (OSError, ValueError):
            return False

    def untouched(self, owner: UUID) -> bool:
        """Say whether it is certain that no command ran in a workplace."""
        if self.containers is not None:
            return False
        try:
            return not read_note(self.of(owner)).container
        except (OSError, ValueError):
            return False

    def started_for(self, owner: UUID) -> Containers | None:
        """Return what runs commands, when a container can be there for a workplace."""
        if self.containers is not None:
            return self.containers
        return self.with_containers() if self.had_commands(owner) else None

    def at_work(self, owner: UUID) -> Repository:
        """Return a copy in which a command can run at the same time.

        Raise ``CopyError``, or ``PartGoneError`` when there is none.
        """
        if self.containers is not None:
            return self.repository(owner, self.for_commands(owner), contained=True)
        try:
            contained = read_note(self.of(owner)).container
        except (OSError, ValueError):
            # Nobody knows whether commands ran in it. One that is gone says so first.
            _ = Parts(self.of(owner)).working_copy
            raise CopyError("The workplace is closed.") from None
        return self.repository(owner, self.of(owner), contained=contained)

    def repository(self, owner: UUID, folder: Path, *, contained: bool) -> Repository:
        """Return the copy in a workplace. Raise ``PartGoneError`` without one.

        ``contained`` says that commands ran in it. A worker that has a sandbox does
        not depend on that. Its Git runs there in each case.
        """
        parts = Parts(folder)
        copy = parts.working_copy
        if not contained and self.containers is None:
            return OnMachine(copy)
        # Git takes work from a file that lies in one of them.
        parts.make()
        return InContainer(self.with_containers(), box_of(owner, folder))

    def _withdrawn(self, owner: UUID) -> Path:
        return self.below / f"{owner}.closing"

    def is_withdrawn(self, owner: UUID) -> bool:
        """Say whether a workplace has its other name already."""
        return self._withdrawn(owner).is_dir()

    def withdrawn(self, owner: UUID) -> Path | None:
        """Give a workplace another name, so that no agent works in it any more.

        Return ``None`` when there is none. Raise ``CopyError`` when another
        copy that was made from this one still has to come back to it.
        """
        folder, withdrawn = self.of(owner), self._withdrawn(owner)
        if folder.is_dir():
            if any_made_from(owner, self.below):
                raise CopyError("A copy that was made from this one is still there.")
            try:
                folder.rename(withdrawn)
            except OSError:
                raise CopyError("The workplace is in use.") from None
        return withdrawn if withdrawn.is_dir() else None
