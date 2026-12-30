"""Find the actions and the hooks that a repository names, and ask for newer ones.

Both are repositories at github.com, and a tag there is a version.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Final

from pinned.asking import Asking, NoAnswerError
from pinned.pins import Newer, Pin, entries, is_young, yaml_files
from pinned.repository import Files, Lines
from pinned.steps import Numbered

ACTION: Final = "action"
HOOK: Final = "hook for commits"
_OF_ACTIONS: Final = re.compile(r"(^|/)(\.github/.*|action\.ya?ml)$")
_OF_HOOKS: Final = r"\.pre-commit-config\.ya?ml"
_REPOSITORY: Final = re.compile(
    r"[a-z0-9](?:[a-z0-9-]{0,38})/(?!\.{1,2}(?:$|/))[a-z0-9._-]{1,100}", re.IGNORECASE
)
_AT_GITHUB: Final = re.compile(r"https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?")
_COMMIT: Final = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_TAG_LINE: Final = re.compile(
    rb"^[0-9a-f]{4}([0-9a-f]{40}|[0-9a-f]{64}) refs/tags/([\w.+-]{1,100})(\^\{\})?$",
    re.MULTILINE,
)
_RELEASE: Final = re.compile(
    r"<id>tag:github\.com,2008:Repository/\d+/([\w.+-]{1,100})</id>\s*"
    r"<updated>([\dT:Z+-]{10,30})</updated>"
)


def find(files: Files) -> list[Pin]:
    """Return the actions of the workflows and the hooks for commits."""
    found: list[Pin] = []
    for lines in yaml_files(files):
        if _OF_ACTIONS.search(lines.file):
            found += _actions(lines)
    for name in files.like(_OF_HOOKS):
        found += _hooks(Lines(name, files.text(name)))
    return found


def _actions(lines: Lines) -> Iterator[Pin]:
    for number, key, value in entries(lines):
        # One of the repository itself has no version, and an image is no action.
        if key != "uses" or "@" not in value or value.startswith(("./", "docker:")):
            continue
        path, _, version = value.partition("@")
        name = "/".join(path.split("/")[:2])
        yield _pin(ACTION, name, version, lines, number)


def _hooks(lines: Lines) -> Iterator[Pin]:
    repository = ""
    for number, key, value in entries(lines):
        if key == "repo":
            repository = value
        elif key == "rev" and repository not in ("", "local", "meta"):
            at = _AT_GITHUB.fullmatch(repository)
            yield _pin(HOOK, at[1] if at else repository, value, lines, number)


def _pin(kind: str, name: str, version: str, lines: Lines, number: int) -> Pin:
    closed = "" if _REPOSITORY.fullmatch(name) else "it is no repository at github.com"
    remark, commit = lines.remark(number), ""
    if _COMMIT.fullmatch(version):
        version, commit = "", version
    elif not closed and Numbered.read(version) is None:
        closed = f"it follows `{version}`, which is no version"
    return Pin(kind, name, version, lines.place(number), remark, commit, closed)


def ask(
    asking: Asking, pins: Iterable[Pin], now: datetime
) -> dict[Pin, Newer | NoAnswerError]:
    """Return what there is for each of them, or why nothing is known."""
    those = [one for one in pins if not one.closed]
    names = [one.name for one in those]
    tags, missing = asking.many(lambda name: _tags(asking, name), names)
    found: dict[Pin, Newer | NoAnswerError] = {
        pin: missing[pin.name] for pin in those if pin.name in missing
    }
    newer = {pin: _newer(pin, tags[pin.name]) for pin in those if pin.name in tags}
    changed = {pin.name for pin, one in newer.items() if one.near or one.newest}
    days, _ = asking.many(lambda name: _days(asking, name), changed)
    for pin, one in newer.items():
        there, known = tags[pin.name], days.get(pin.name, {})
        young = [
            f"the release {tag} is younger than three days"
            for tag in dict.fromkeys(filter(None, (one.near, one.newest)))
            if is_young(_day(tag, there, known), now)
        ]
        found[pin] = Newer(one.near, one.newest, (*one.notes, *young), one.page)
    return found


def _day(tag: str, tags: dict[str, str], days: dict[str, datetime]) -> datetime | None:
    """Return the day of a release. A short tag such as ``v7`` names the same one."""
    same = (days[one] for one in days if tags.get(one) == tags[tag])
    return days.get(tag) or next(same, None)


def _tags(asking: Asking, name: str) -> dict[str, str]:
    """Return the tags of a repository with the commit that each one names."""
    url = f"https://github.com/{name}/info/refs?service=git-upload-pack"
    tags: dict[str, str] = {}
    for commit, tag, _ in _TAG_LINE.findall(asking.ask(url, accept="*/*").content):
        # A tag with a text of its own stands there twice, and its commit comes last.
        tags[tag.decode()] = commit.decode()
    return tags


def _days(asking: Asking, name: str) -> dict[str, datetime]:
    """Return the days of the last releases of a repository."""
    url = f"https://github.com/{name}/releases.atom"
    text = asking.ask(url, accept="application/atom+xml").content.decode(
        "utf-8", "replace"
    )
    days = {}
    for tag, day in _RELEASE.findall(text):
        try:
            days[tag] = datetime.fromisoformat(day)
        except ValueError:
            continue
    return {tag: day for tag, day in days.items() if day.tzinfo}


def _newer(pin: Pin, tags: dict[str, str]) -> Newer:
    page = f"https://github.com/{pin.name}/releases"
    read = [one for one in map(Numbered.read, tags) if one and not one.after]
    versions = sorted(read, key=lambda one: one.numbers)
    today, notes = pin.version, list[str]()
    if pin.checksum:
        same = [one.text for one in versions if tags[one.text] == pin.checksum]
        today = same[-1] if same else ""
        notes.append(
            f"the commit is that of {today}" if today else "the commit has no tag"
        )
    elif today not in tags:
        notes.append("this tag is not there any more")
    now = Numbered.read(today)
    if now is None or not versions:
        return Newer(notes=tuple(notes), page=page)
    last = versions[-1]
    alike = [one for one in versions if one.numbers[0] == now.numbers[0]]
    near = alike[-1] if alike else now
    result = {"near": "", "newest": ""}
    if near.numbers > now.numbers and tags[near.text] != tags.get(now.text):
        result["near"] = near.text
        if len(now.numbers) == 1 and now.text in tags:
            notes.append(
                f"the tag {now.text} stands still and does not name {near.text}"
            )
    if last.numbers[0] > now.numbers[0]:
        result["newest"] = _tag_for(last, now, versions, tags)
    # Who changes the version has to change the commit too.
    for tag in dict.fromkeys(filter(None, result.values() if pin.checksum else ())):
        notes.append(f"the commit of {tag} is {tags[tag]}")
    return Newer(result["near"], result["newest"], tuple(notes), page)


def _tag_for(
    last: Numbered, now: Numbered, versions: list[Numbered], tags: dict[str, str]
) -> str:
    """Return the tag of the newest version that is as long as the one of today.

    A short one such as ``v7`` counts only when it names the newest version.
    """
    length = len(now.numbers)
    for one in versions:
        if one.numbers == last.numbers[:length] and tags[one.text] == tags[last.text]:
            return one.text
    return last.text
