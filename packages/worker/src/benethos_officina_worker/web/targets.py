"""Find what a page names as other pages."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin

# An address in a plain text. What ends a sentence or a bracket is no part of it.
_ADDRESS = re.compile(r"https?://[^\s<>\"'`|]+", re.IGNORECASE)
_BEHIND = ".,;:!?)]}*"


@dataclass(frozen=True)
class Target:
    """The address of a page that another one names, and the words that stand for it."""

    address: str
    words: str = ""


def targets_of_page(html: str, page: str) -> tuple[Target, ...]:
    """Return where the links of a page lead. ``page`` is its address."""
    parser = _Links()
    parser.feed(html)
    parser.close()
    return tuple(_whole(parser, page))


def targets_of_text(text: str) -> tuple[Target, ...]:
    """Return the whole addresses in a plain text."""
    return tuple(Target(one.rstrip(_BEHIND)) for one in _ADDRESS.findall(text))


def _whole(parser: _Links, page: str) -> Iterator[Target]:
    try:
        # A page can say from where its links count.
        start = urljoin(page, parser.start or "")
    except ValueError:
        start = page
    for address, words in parser.found:
        try:
            yield Target(urljoin(start, address.strip()), "".join(words))
        except ValueError:
            # Python cannot take it apart, so nobody asks for it.
            continue


class _Links(HTMLParser):
    """Collects the links of a page, also those that stand in its menu."""

    def __init__(self) -> None:
        super().__init__()
        self.start: str | None = None
        self.found: list[tuple[str, list[str]]] = []
        self._in_link = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in {"a", "base"}:
            return
        address = dict(attrs).get("href")
        if tag == "base":
            self.start = self.start or address
            return
        # A link ends where the next one begins.
        self._in_link = address is not None
        if address is not None:
            self.found.append((address, []))

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._in_link = False

    def handle_data(self, data: str) -> None:
        if self._in_link:
            self.found[-1][1].append(data)
