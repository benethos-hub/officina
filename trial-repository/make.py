"""Make the trial repository from scratch at a path.

It holds what lies in the folder ``content`` as one commit on the branch
``main``. No configuration of Git on this machine is read. With ``--as`` it is made
below a folder of repositories, and its README ends with its name.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

CONTENT = Path(__file__).resolve().parent / "content"


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the script and return its exit code."""
    parser = argparse.ArgumentParser(description="Make the trial repository.")
    parser.add_argument(
        "path",
        type=Path,
        help="a folder that is new or empty, or with --as a folder of repositories",
    )
    parser.add_argument(
        "--as",
        dest="known_as",
        type=_word,
        metavar="WORD",
        help="the name of the repository in a folder of repositories",
    )
    parser.add_argument("--name", required=True, help="the author of the commit")
    parser.add_argument(
        "--address", required=True, help="the address of the author, not a real one"
    )
    chosen = parser.parse_args(arguments)
    path: Path = chosen.path
    if chosen.known_as is not None:
        path /= chosen.known_as
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        print(f"{path} exists and is not an empty folder.", file=sys.stderr)
        return 2
    shutil.copytree(
        CONTENT,
        path,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    if chosen.known_as is not None:
        with (path / "README.md").open("a", encoding="utf-8", newline="\n") as readme:
            readme.write(f"\nThis is the repository `{chosen.known_as}`.\n")
    _git(path, "init", "--quiet", "--template=", "--initial-branch=main")
    _git(path, "add", "--all")
    author = ("-c", f"user.name={chosen.name}", "-c", f"user.email={chosen.address}")
    _git(path, *author, "commit", "--quiet", "--message=Work out parking fees")
    return 0


def _word(text: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", text):
        raise argparse.ArgumentTypeError(
            "small letters and digits, in words joined by a hyphen"
        )
    return text


def _git(path: Path, *arguments: str) -> None:
    # A variable of Git could name another repository or another author.
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    environment |= {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", *arguments], cwd=path, env=environment, check=True)


if __name__ == "__main__":
    sys.exit(main())
