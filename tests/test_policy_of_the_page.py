"""The page keeps to what the server lets a browser do for it.

The server hands the built pages out with a policy under which a browser runs files
alone. The server of the build has no such policy, so a page that breaks it fails there
unseen.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class _InThePage(HTMLParser):
    """Finds each script and each style that stands in the page itself."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if tag == "style" or (tag == "script" and not given.get("src")):
            self.found.append(tag)
        self.found += [
            f"{tag} {name}" for name in given if name == "style" or name[:2] == "on"
        ]


def _found_in(text: str) -> list[str]:
    reader = _InThePage()
    reader.feed(text)
    return reader.found


def test_the_page_brings_no_script_and_no_style_of_its_own() -> None:
    page = ROOT / "packages" / "frontend" / "index.html"
    assert _found_in(page.read_text(encoding="utf-8")) == []


def test_each_of_them_is_found() -> None:
    text = (
        '<script src="/a.js"></script><script>run()</script><style>p {}</style>'
        '<p style="color: red" onclick="run()">A text.</p>'
    )
    assert _found_in(text) == ["script", "style", "p style", "p onclick"]
