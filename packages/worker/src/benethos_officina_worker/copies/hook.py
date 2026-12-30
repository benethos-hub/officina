"""Refuse a commit of an agent with a large file, or without the files of a folder.

Git runs the hook when an agent commits. What it says reaches the agent with the output
of its command. An agent can go around it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from benethos_officina_worker.shared.parts import TEMP

_BEGIN: Final = r"""#!/bin/sh
# Each new or changed entry of the commit in two lines: what is said about it, its path.
entries() {
    git diff --cached --raw --no-abbrev --no-renames --ignore-submodules=none \
        --diff-filter=d -z | tr '\0' '\n'
}
refused=0
"""

_LARGE_FILES: Final = r"""
large=$(entries | while IFS= read -r about && IFS= read -r path; do
    set -- $about
    size=$(git cat-file -s "$4" 2>/dev/null)
    [ "${{size:-0}}" -gt {largest} ] && printf '%s\n' "$path"
done)
if [ -n "$large" ]; then
    refused=1
    cat >&2 <<END
Nothing was committed. These files are above {megabytes:g} megabytes:
$large
Take each of them out with: git restore --staged <file>
END
fi
"""

# Git stores a pointer for a folder with a repository of its own. A merge can bring a
# submodule of the project, which is such a pointer too. Its folder is empty then.
# A second working tree of the copy looks like such a folder. A file in it leads to what
# the copy keeps for it.
# At its end an agent is reminded of the files in the part for work in between. A name
# with a dot in front is not among them.
_FOLDERS: Final = rf"""
inner() {{
    entries | while IFS= read -r about && IFS= read -r path; do
        set -- "$1" $about
        [ "$3" = 160000 ] && [ "$2" != :160000 ] &&
            [ -n "$(ls -A "./$path" 2>/dev/null)" ] || continue
        case $(cat "./$path/.git" 2>/dev/null) in
            */.git/worktrees/*) kind=tree ;;
            *) kind=other ;;
        esac
        [ "$kind" = "$1" ] && printf '%s\n' "$path"
    done
}}
trees=$(inner tree)
if [ -n "$trees" ]; then
    refused=1
    cat >&2 <<END
Nothing was committed. Each of these folders is a second working tree:
$trees
It holds the files of this repository once more. Commit what is new in there and
remove it. Its branch stays, so you can still merge that:
git rm --cached -qf <folder>; git worktree remove <folder>
END
fi
folders=$(inner other)
if [ -n "$folders" ]; then
    refused=1
    cat >&2 <<END
Nothing was committed. Each of these folders holds a repository of its own.
None of the files in there would be in the commit:
$folders
To take the files in, put that repository away:
mv <folder>/.git ../{TEMP}/.<name>.git; git rm --cached -qf <folder> && git add <folder>
To leave the folder out, move it as a whole:
git rm --cached -qf <folder> && mv <folder> ../{TEMP}/
END
fi
"""

_END: Final = """
exit $refused
"""


def write_hook(folder: Path, largest: int | None) -> None:
    """Let Git refuse such a commit in a new copy.

    A file is large when it has more than ``largest`` bytes. Without it no file is.
    """
    text = _BEGIN
    if largest is not None:
        text += _LARGE_FILES.format(largest=largest, megabytes=largest / 1_000_000)
    hook = folder / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(text + _FOLDERS + _END, encoding="utf-8", newline="\n")
    hook.chmod(0o755)
