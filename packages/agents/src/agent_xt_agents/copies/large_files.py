"""Keep files above a limit out of the commits of a copy."""

from __future__ import annotations

from pathlib import Path

from agent_xt_agents.copies.git import Repository

# Git runs it when an agent commits. What it says reaches the agent with the output
# of its command.
_HOOK = """#!/bin/sh
large=$(
    git -c core.quotePath=false diff --cached --raw --no-abbrev --no-renames \\
        --diff-filter=d |
    while read -r _ _ _ blob _ path; do
        size=$(git cat-file -s "$blob" 2>/dev/null)
        [ "${{size:-0}}" -gt {largest} ] && printf '%s\\n' "$path"
    done
)
[ -z "$large" ] && exit 0
cat >&2 <<END
Nothing was committed. These files are above {megabytes:g} megabytes:
$large
Take each of them out with: git restore --staged <file>
END
exit 1
"""


def refuse_large_files(folder: Path, largest: int) -> None:
    """Let Git refuse a commit of an agent in a new copy that holds a large file."""
    hook = folder / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    text = _HOOK.format(largest=largest, megabytes=largest / 1_000_000)
    hook.write_text(text, encoding="utf-8", newline="\n")
    hook.chmod(0o755)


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
