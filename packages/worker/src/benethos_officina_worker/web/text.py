"""Turn a page of the web into plain text."""

from __future__ import annotations

import re
from html.parser import HTMLParser

# What these hold is no text for a reader.
_LEFT_OUT = frozenset({"script", "style", "template", "noscript", "svg", "nav"})
# These begin and end a line.
_BLOCKS = frozenset(
    "address article aside blockquote br dd div dl dt fieldset figcaption figure footer"
    " form h1 h2 h3 h4 h5 h6 header hr li main ol p pre section table tr ul".split()
)
_CELLS = frozenset({"td", "th"})
_SPACE = re.compile(r"\s+")
# A longer line is parted, so that every part of a page can be read.
_LONGEST_LINE = 2_000


def lines_of_page(html: str) -> list[str]:
    """Return the text of a page, with its title as the first line."""
    parser = _Text()
    parser.feed(html)
    parser.close()
    title = _SPACE.sub(" ", "".join(parser.title)).strip()
    # A title that is not closed holds the whole page, so it is parted too.
    return lines_of_text(title) + lines_of_text("".join(parser.text))


def lines_of_text(text: str) -> list[str]:
    """Part a text into lines, without the empty ones and none too long."""
    lines = []
    for line in text.replace("\x00", "\ufffd").splitlines():
        line = line.rstrip()
        for start in range(0, len(line), _LONGEST_LINE):
            lines.append(line[start : start + _LONGEST_LINE])
    return lines


class _Text(HTMLParser):
    """Collects the text of a page and the breaks between its lines."""

    def __init__(self) -> None:
        super().__init__()
        self.title: list[str] = []
        self.text: list[str] = []
        self._open: str | None = None
        self._depth = 0
        self._in_title = False
        self._as_written = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._open is not None:
            # Only the end of the same element ends what is left out.
            self._depth += tag == self._open
        elif tag in _LEFT_OUT:
            self._open, self._depth = tag, 1
        elif tag == "title":
            self._in_title = True
        elif tag in _BLOCKS:
            self.text.append("\n")
            self._as_written += tag == "pre"
            if tag == "li":
                self.text.append("- ")
        elif tag in _CELLS:
            self.text.append(" | ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._open is None and tag in _BLOCKS:
            self.text.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._open is not None:
            self._depth -= tag == self._open
            if self._depth == 0:
                self._open = None
        elif tag == "title":
            self._in_title = False
        elif tag in _BLOCKS:
            self.text.append("\n")
            self._as_written -= tag == "pre" and self._as_written > 0

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title.append(data)
        elif self._open is None:
            self.text.append(data if self._as_written else self._closed_up(data))

    def _closed_up(self, data: str) -> str:
        """Make every space a single one, and none at the start of a line."""
        data = _SPACE.sub(" ", data)
        begins = not self.text or self.text[-1].endswith("\n")
        return data.lstrip() if begins else data
