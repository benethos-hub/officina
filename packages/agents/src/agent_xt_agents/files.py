"""Read the files and list the folders of the working directory."""

from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath

from agent_xt_common.texts import MAX_TEXT

# The most names in the list of one folder.
MAX_ENTRIES = 500
_GOES_ON = f"\n[The file goes on. These are its first {MAX_TEXT} characters.]"


class FileRefusedError(Exception):
    """A file is not read. The text says why, in words for the model."""


def read_text(directory: Path, path: str) -> str:
    """Return the text of a file below a directory, cut at ``MAX_TEXT``."""
    file = _inside(directory, path)
    if file.is_dir():
        raise FileRefusedError(f"{path} is a folder. Name a file.")
    if not file.is_file():
        raise FileRefusedError(f"There is no file {path}.")
    try:
        with file.open(encoding="utf-8") as opened:
            text = opened.read(MAX_TEXT + 1)
    except UnicodeDecodeError:
        raise FileRefusedError(f"{path} is no text file.") from None
    except OSError:
        raise FileRefusedError(f"{path} cannot be read.") from None
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + _GOES_ON


def list_folder(directory: Path, path: str) -> str:
    """Return the names in a folder, one in a line. A folder ends with a slash."""
    folder = _inside(directory, path)
    if folder.is_file():
        raise FileRefusedError(f"{path} is a file. Name a folder.")
    if not folder.is_dir():
        raise FileRefusedError(f"There is no folder {path}.")
    try:
        entries = sorted(folder.iterdir(), key=lambda entry: entry.name)
        names = [entry.name + "/" * entry.is_dir() for entry in entries]
    except OSError:
        raise FileRefusedError(f"{path} cannot be read.") from None
    if not names:
        return "The folder is empty."
    shown = names[:MAX_ENTRIES]
    if len(names) > MAX_ENTRIES:
        shown.append(f"[{len(names) - MAX_ENTRIES} more are not shown.]")
    return "\n".join(shown)


def _inside(directory: Path, path: str) -> Path:
    """Resolve a path and refuse it when it leaves the directory."""
    windows = PureWindowsPath(path)
    # A path of the other system is refused too, so the answer does not
    # depend on where the agent runs.
    if windows.drive or windows.root or PurePosixPath(path).is_absolute():
        raise FileRefusedError(
            "The path is absolute. Give a path inside the working directory."
        )
    root = directory.resolve()
    try:
        # Follows links, so a link that points outside is seen as such.
        file = (root / path).resolve()
    except (OSError, ValueError):
        raise FileRefusedError("The path is not valid.") from None
    if not file.is_relative_to(root):
        raise FileRefusedError(f"{path} is outside the working directory.")
    return file
