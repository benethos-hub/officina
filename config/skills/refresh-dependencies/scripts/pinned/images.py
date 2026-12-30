"""Find the images of containers that a repository names, and ask for newer ones."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Final

from pinned.asking import Asking, NoAnswerError
from pinned.pins import Newer, Pin, entries, paths, yaml_files
from pinned.repository import Files, Lines
from pinned.steps import newer_alike

KIND: Final = "image"
_CONTAINER_FILE: Final = r"(.*[._-])?(dockerfile|containerfile)([._-].*)?"
_STEP: Final = re.compile(
    r"\s*(?:FROM\s+(?:--\S+\s+)*(?P<image>\S+)(?:\s+AS\s+\S+)?"
    r"|COPY\s+(?:--\S+\s+)*?--from=(?P<copied>\S+)\s.*"
    r"|ARG\s+(?P<name>\w+)(?:=(?P<value>\S*))?"
    r"|\#\s*syntax\s*=\s*(?P<syntax>\S+))\s*",
    re.IGNORECASE,
)
_VARIABLE: Final = re.compile(r"\$(?:(\w+)|\{(\w+)(?::?-([^}]*))?\})")
_PATH: Final = re.compile(
    r"[a-z0-9]+(?:[._-]+[a-z0-9]+)*(?:/[a-z0-9]+(?:[._-]+[a-z0-9]+)*)*"
)
_TAG: Final = re.compile(r"\w[\w.-]{0,127}", re.ASCII)
_CHECKSUM: Final = re.compile(r"sha256:[0-9a-f]{64}")
_NEXT: Final = re.compile(r'<(/v2/[^>]+)>;\s*rel="?next"?')
_MOST_PAGES: Final = 40
_FORMS: Final = ", ".join(
    f"application/vnd.{one}+json"
    for one in (
        "oci.image.index.v1",
        "docker.distribution.manifest.list.v2",
        "oci.image.manifest.v1",
        "docker.distribution.manifest.v2",
    )
)
_HUB: Final = "docker.io"
_HUB_NAMES: Final = (_HUB, "index.docker.io", "registry-1.docker.io")


@dataclass(frozen=True)
class _Registry:
    host: str
    # Where a token for everybody comes from, if one is needed.
    token: str = ""


_REGISTRIES: Final = {
    _HUB: _Registry(
        "registry-1.docker.io",
        "https://auth.docker.io/token?service=registry.docker.io&scope=repository:{}:pull",
    ),
    "ghcr.io": _Registry(
        "ghcr.io", "https://ghcr.io/token?service=ghcr.io&scope=repository:{}:pull"
    ),
    "quay.io": _Registry("quay.io"),
    "mcr.microsoft.com": _Registry("mcr.microsoft.com"),
}


@dataclass(frozen=True)
class _Place:
    """Where the tags of an image are."""

    registry: str
    path: str


def find(files: Files) -> list[Pin]:
    """Return the images with a tag or a checksum. Others are not pinned."""
    found: list[Pin] = []
    for name in files.like(_CONTAINER_FILE):
        found += _in_container_file(Lines(name, files.text(name)))
    texts = list(yaml_files(files))
    for lines in texts:
        for number, key, value in entries(lines):
            if key == "uses" and value.startswith("docker://"):
                value = value.removeprefix("docker://")
                found += _pins(value, lines, number, lines.remark(number))
            elif key == "image":
                value = _filled(value, {})
                found += _pins(value, lines, number, lines.remark(number))
    # Any other file can name them too. Nobody outside may know such a name.
    built = _built(texts)
    why = "a service of this repository builds it"
    return [
        replace(one, closed=why) if _same(one.name) in built else one for one in found
    ]


def _built(texts: Iterable[Lines]) -> set[_Place | str]:
    """Return the images that a file for Compose builds.

    One file of a folder can name the image of a service, and another one what it is
    built from. A block that several services share has a name such as ``x-shop``.
    """
    building, named = set(), dict[tuple[str, ...], list[str]]()
    for lines in texts:
        if not any(one.startswith("services:") for one in lines.all):
            continue
        images = {at: value for at, key, value in entries(lines) if key == "image"}
        for number, path in paths(lines):
            *above, key = path
            if path[0] != "services" and not path[0].startswith("x-"):
                continue
            block = (posixpath.dirname(lines.file), *above)
            if key == "build":
                building.add(block)
            elif key == "image" and number in images:
                name, _, _ = _apart(_filled(images[number], {}))
                named.setdefault(block, []).append(name)
    return {_same(name) for block in building for name in named.get(block, ())}


def _in_container_file(lines: Lines) -> Iterator[Pin]:
    values: dict[str, str] = {}
    for number, line in enumerate(lines.all):
        step = _STEP.fullmatch(line)
        if step is None:
            continue
        if step["name"]:
            values[step["name"]] = (step["value"] or "").strip("\"'")
        # This can also be the name of a stage. It has no tag, so it is left out.
        image = step["image"] or step["copied"] or step["syntax"] or ""
        # A comment has a line of its own there.
        remark = lines.remark(number, len(line))
        yield from _pins(_filled(image, values), lines, number, remark)


def _filled(text: str, values: dict[str, str]) -> str:
    """Put the values that stand in the file into the places of variables."""

    def value(found: re.Match[str]) -> str:
        return values.get(found[1] or found[2]) or found[3] or found[0]

    return _VARIABLE.sub(value, text)


def _apart(text: str) -> tuple[str, str, str]:
    """Return the name, the tag and the checksum of an image."""
    named, _, checksum = text.partition("@")
    name, colon, tag = named.rpartition(":")
    return (name, tag, checksum) if colon and "/" not in tag else (named, "", checksum)


def _pins(text: str, lines: Lines, number: int, remark: str) -> Iterator[Pin]:
    name, tag, checksum = _apart(text)
    if not (tag or checksum) or "//" in name or " " in text:
        return
    closed = ""
    if "$" in text:
        closed = "a variable stands in it"
    elif _place(name) is None:
        closed = "it comes from a registry that this program does not ask"
    yield Pin(KIND, name, tag, lines.place(number), remark, checksum, closed)


def _place(name: str) -> _Place | None:
    """Return where an image comes from, if that is one of the public registries."""
    first, slash, rest = name.partition("/")
    if slash and (first == "localhost" or "." in first or ":" in first):
        registry, path = _HUB if first in _HUB_NAMES else first, rest
    else:
        registry, path = _HUB, name
    if registry not in _REGISTRIES or not _PATH.fullmatch(path):
        return None
    if registry == _HUB and "/" not in path:
        path = f"library/{path}"
    return _Place(registry, path)


def _same(name: str) -> _Place | str:
    """Return the same for every way to write a name."""
    return _place(name) or name


def ask(asking: Asking, pins: Iterable[Pin]) -> dict[Pin, Newer | NoAnswerError]:
    """Return what there is for each image, or why nothing is known."""
    those = [one for one in pins if not one.closed]
    places = {pin: place for pin in those if (place := _place(pin.name)) is not None}
    lists, missing = asking.many(lambda one: _Tags(asking, one), places.values())
    found: dict[Pin, Newer | NoAnswerError] = {
        pin: missing[place] for pin, place in places.items() if place in missing
    }
    there = {pin: lists[place] for pin, place in places.items() if place in lists}
    answers, wrong = asking.many(lambda pin: there[pin].newer(pin), there)
    return found | answers | wrong


class _Tags:
    """The tags of one image."""

    def __init__(self, asking: Asking, place: _Place) -> None:
        self._asking, self._place = asking, place
        registry = _REGISTRIES[place.registry]
        self._address = f"https://{registry.host}/v2/{place.path}"
        self._token = ""
        if registry.token:
            answer = asking.ask(registry.token.format(place.path)).data()
            token = answer.get("token") if isinstance(answer, dict) else None
            self._token = token if isinstance(token, str) else ""
        self._tags = self._all_tags(registry.host)

    def _all_tags(self, host: str) -> list[str]:
        tags: list[str] = []
        url = f"{self._address}/tags/list?n=1000"
        for _ in range(_MOST_PAGES):
            answer = self._asking.ask(url, token=self._token)
            data = answer.data()
            listed = data.get("tags") if isinstance(data, dict) else None
            for one in listed if isinstance(listed, list) else ():
                if isinstance(one, str) and _TAG.fullmatch(one):
                    tags.append(one)
            following = _NEXT.search(answer.headers.get("Link", ""))
            if following is None:
                return tags
            url = f"https://{host}{following[1]}"
        raise NoAnswerError(f"{host} has more tags of it than can be read")

    def newer(self, pin: Pin) -> Newer:
        near, newest = newer_alike(pin.version, self._tags)
        notes = []
        if pin.version and pin.version not in self._tags:
            notes.append("this tag is not there any more")
        elif pin.version and pin.checksum:
            now = self._checksum(pin.version)
            if now and now != pin.checksum:
                notes.append(f"it was built anew under the same tag: {now}")
        elif not pin.version:
            notes.append("it has a checksum and no tag, so nothing can be compared")
        # Who changes the tag has to change the checksum too.
        for tag in dict.fromkeys(one for one in (near, newest) if one and pin.checksum):
            notes.append(f"the checksum of {tag} is {self._checksum(tag) or 'unknown'}")
        return Newer(near or "", newest or "", tuple(notes), self._page())

    def _checksum(self, tag: str) -> str:
        url = f"{self._address}/manifests/{tag}"
        answer = self._asking.ask(url, accept=_FORMS, token=self._token, only_head=True)
        checksum = answer.headers.get("Docker-Content-Digest", "")
        return checksum if _CHECKSUM.fullmatch(checksum) else ""

    def _page(self) -> str:
        path = self._place.path
        if self._place.registry == "quay.io":
            return f"https://quay.io/repository/{path}"
        if self._place.registry != _HUB:
            return ""
        kind = "_" if path.startswith("library/") else "r"
        return f"https://hub.docker.com/{kind}/{path.removeprefix('library/')}"
