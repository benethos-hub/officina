"""What the worker writes down beside a workplace when it makes it."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel

from benethos_officina_common.messaging.event_data import BranchLeftData


class Note(BaseModel):
    """What is written down of one workplace."""

    # Whether the workplace holds a working copy.
    has_copy: bool
    # The owner of the copy that it was made from.
    origin: UUID | None
    # The commit with which the copy began.
    start: str | None
    # Whether a container was started for it. Its commands can leave something
    # behind that Git runs, so a worker without a container leaves it alone then.
    container: bool = False
    # The branches from below that went along to the place the copy came from. They are
    # named until the server knows them, also when the copy is gone.
    left: tuple[BranchLeftData, ...] = ()


def read_note(workplace: Path) -> Note:
    """Return the note of a workplace.

    Raise ``OSError`` when it is not there and ``ValueError`` when it cannot be read.
    """
    return Note.model_validate_json(_file(workplace).read_bytes())


def write_note(workplace: Path, note: Note) -> None:
    """Write the note of a workplace. It takes the place of the one before."""
    file = _file(workplace)
    # A worker that is lost in the middle leaves the old note.
    new = file.with_suffix(f".{uuid4().hex}")
    new.write_text(note.model_dump_json(), encoding="utf-8")
    new.replace(file)


def forget(workplace: Path) -> None:
    """Remove the note of a workplace. One that is gone does no harm."""
    _file(workplace).unlink(missing_ok=True)


def any_made_from(owner: UUID, folder: Path) -> bool:
    """Say whether a workplace in a folder was made from the copy of ``owner``."""
    return any(_origin(file) == owner for file in folder.glob("*.json"))


def _file(workplace: Path) -> Path:
    return workplace.with_suffix(".json")


def _origin(file: Path) -> UUID | None:
    try:
        return Note.model_validate_json(file.read_bytes()).origin
    except (OSError, ValueError):
        return None
