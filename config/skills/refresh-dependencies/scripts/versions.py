"""List the versions that a repository pins with what is newer, or say what moved.

It asks public sources alone and changes nothing in the repository.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import BaseHandler

from pinned.asking import Asking
from pinned.measuring import measured
from pinned.moved import Moved
from pinned.python_versions import Version
from pinned.report import Report
from pinned.repository import (
    RepositoryError,
    files_now,
    files_of,
    top_of_repository,
)

# What the agent alone reads goes into a folder with the name of the skill. The system
# reminds nobody to save a file there.
_FOLDER = "refresh-dependencies"


def main(arguments: Sequence[str] | None = None, web: BaseHandler | None = None) -> int:
    """Run the program and return its exit code. A test hands in a web of its own."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="what is pinned, and what there is that is newer")
    moved = commands.add_parser("moved", help="what changed since a commit")
    moved.add_argument("commit", help="the commit to compare with")
    chosen = parser.parse_args(arguments)
    try:
        top = top_of_repository()
        if chosen.command == "moved":
            return _show_moved(top, chosen.commit)
        return _show_list(top, Asking(web))
    except RepositoryError as error:
        print(error, file=sys.stderr)
        return 1


def _show_list(top: Path, asking: Asking) -> int:
    running = Version(sys.version_info[:3])
    found = measured(files_now(top), asking, datetime.now(UTC), running)
    if asking.is_silent:
        print(
            "No source answered. Perhaps commands have no network here. So this"
            " program cannot say what is newer.",
            file=sys.stderr,
        )
        return 1
    report = Report(found)
    print(report.short)
    print(f"\n{_saved(top, 'versions.md', report.whole)}")
    return 0


def _show_moved(top: Path, commit: str) -> int:
    moved = Moved(files_of(top, commit), files_now(top), commit)
    print(moved.short)
    print(f"\n{_saved(top, 'moved.md', moved.whole)}")
    return 0


def _saved(top: Path, name: str, text: str) -> str:
    """Save the whole of it beside the repository, and say where."""
    temp = top.parent / "temp"
    if not temp.is_dir():
        return "The whole was not saved, since there is no folder ../temp."
    (temp / _FOLDER).mkdir(exist_ok=True)
    (temp / _FOLDER / name).write_text(f"{text}\n", encoding="utf-8", newline="\n")
    return f"The whole lies in ../temp/{_FOLDER}/{name}."


if __name__ == "__main__":
    sys.exit(main())
