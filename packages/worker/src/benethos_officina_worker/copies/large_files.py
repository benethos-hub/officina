"""Keep files above a limit out of the commits of a copy."""

from __future__ import annotations

from benethos_officina_worker.copies.git import Repository


def leave_out_large_files(copy: Repository, largest: int) -> int:
    """Take new and changed files above the limit out of the next commit.

    Return how many there are. They stay in the folder.
    """
    before = _files(copy, "HEAD")
    now = _files(copy, copy.git("write-tree"))
    large = [
        path
        for path, (blob, size) in now.items()
        if size > largest and before.get(path) != (blob, size)
    ]
    if large:
        copy.git("--literal-pathspecs", "reset", "--quiet", "--", *large)
    return len(large)


def _files(copy: Repository, tree: str) -> dict[str, tuple[str, int]]:
    """Return each file of a tree by its path, with its content and its size."""
    files = {}
    for entry in copy.git("ls-tree", "-r", "--long", "-z", tree).split("\0"):
        about, _, path = entry.partition("\t")
        if path:
            _, _, blob, size = about.split()
            # A repository inside of this one has no size.
            files[path] = (blob, 0 if size == "-" else int(size))
    return files
