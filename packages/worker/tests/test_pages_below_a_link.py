"""An agent reads a page below the address of a link when a page of it names it."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.tools.web import read_page
from benethos_officina_worker.turns.web import MAX_READ, WebOfAgent
from benethos_officina_worker.web.below import MAX_LISTED, pages_below, path_below
from benethos_officina_worker.web.pages import Page, PageError
from benethos_officina_worker.web.targets import (
    Target,
    targets_of_page,
    targets_of_text,
)

GUIDE = "https://docs.example.org/guide/?word=hidden"
BELOW = "https://docs.example.org/guide"
LISTED = "Pages below this link. read_page reads each by its name:"
NOT_KNOWN = "no name of a link of the project"


class Site:
    """Pages with what each of them names. It keeps what is asked for."""

    def __init__(self) -> None:
        self.names: dict[str, tuple[str, ...]] = {}
        self.asked: list[tuple[str, bool, str | None]] = []

    async def fetch(
        self, address: str, *, inside: bool = False, below: str | None = None
    ) -> Page:
        self.asked.append((address, inside, below))
        if address.endswith("gone"):
            raise PageError("Its server answered with status 404.")
        named = self.names.get(address, ())
        html = "".join(f'<a href="{one}">To {one[:9]}</a>' for one in named)
        return Page(address, ["Read on."], targets_of_page(html, address))


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> Site:
    site = Site()
    monkeypatch.setattr("benethos_officina_worker.turns.web.fetch", site.fetch)
    return site


def _context(*links: ProjectLink) -> Any:
    find = AsyncMock(return_value=links or (ProjectLink(name="guide", address=GUIDE),))
    web = WebOfAgent(None, Mock(), AsyncMock(return_value=False), find)
    return Mock(deps=Surroundings(None, Mock(), web=web), find=find)


async def test_a_page_that_a_page_of_the_link_names_is_read(site: Site) -> None:
    site.names = {
        GUIDE: ("install", "https://docs.example.org/prices", "install#two"),
        f"{BELOW}/install": ("/guide/install/windows?step=1",),
    }
    context = _context()
    first = (await read_page(context, "guide")).splitlines()
    assert first[1:] == [
        "1\tRead on.",
        f"2\t{LISTED}",
        "3\tguide/install: To install",
    ]
    second = (await read_page(context, "guide/install")).splitlines()
    assert "from the page install below the link guide of the project." in second[0]
    assert second[-1] == "3\tguide/install/windows?step=1: To /guide/in"
    await read_page(context, "guide/install/windows?step=1")
    assert site.asked == [
        (GUIDE, False, None),
        (f"{BELOW}/install", False, GUIDE),
        (f"{BELOW}/install/windows?step=1", False, GUIDE),
    ]
    assert not any("hidden" in one for one in (*first, *second))


@pytest.mark.parametrize(
    "name",
    [
        "guide/more",
        "guide/",
        "guide/../prices",
        "guide/%2e%2e/prices",
        "other/install",
        f"{BELOW}/install",
        "https://docs.example.org/prices",
    ],
)
async def test_what_no_page_of_the_link_named_is_not_read(
    name: str, site: Site
) -> None:
    site.names = {
        GUIDE: ("install", "/prices", "/guide/../prices", "/guide/%2e%2e/prices")
    }
    context = _context()
    with pytest.raises(ToolFailed, match=NOT_KNOWN):
        await read_page(context, "guide/install")
    await read_page(context, "guide")
    with pytest.raises(ToolFailed, match=NOT_KNOWN):
        await read_page(context, name)
    assert [one for one, _, _ in site.asked] == [GUIDE]


async def test_a_page_below_counts_and_is_kept_for_the_turn(site: Site) -> None:
    names = [f"page-{number}" for number in range(MAX_READ)]
    site.names = {GUIDE: (*names, "gone")}
    context = _context()
    await read_page(context, "guide")
    with pytest.raises(ToolFailed, match="cannot be read. Its server answered"):
        await read_page(context, "guide/gone")
    for name in (*names[:3], *names[:3]):
        await read_page(context, f"guide/{name}")
    with pytest.raises(ToolFailed, match="You have read 5 pages"):
        await read_page(context, f"guide/{names[3]}")
    assert len(site.asked) == MAX_READ


async def test_a_page_below_goes_with_its_link(site: Site) -> None:
    """It may lie inside as its link may, and not after the link leads elsewhere."""
    wiki = "http://wiki.example:8080/fees"
    site.names = {wiki: ("/fees/old", "/fees/new")}
    context = _context(ProjectLink(name="wiki", address=wiki, inside=True))
    await read_page(context, "wiki")
    await read_page(context, "wiki/old")
    assert site.asked[-1] == (f"{wiki}/old", True, wiki)
    context.find.return_value = (ProjectLink(name="wiki", address=GUIDE),)
    for name in ("wiki/old", "wiki/new"):
        with pytest.raises(ToolFailed, match=NOT_KNOWN):
            await read_page(context, name)
    await read_page(context, "wiki")
    assert site.asked[-1] == (GUIDE, False, None)


async def test_a_page_lists_so_many_and_says_when_it_names_more(site: Site) -> None:
    site.names = {GUIDE: tuple(f"page-{number}" for number in range(MAX_LISTED + 1))}
    context = _context()
    lines = (await read_page(context, "guide", 1)).splitlines()
    assert len(lines) == 1 + 2 + MAX_LISTED + 1
    assert lines[-1].endswith("The page names more. Only 200 are listed.")
    with pytest.raises(ToolFailed, match=NOT_KNOWN):
        await read_page(context, f"guide/page-{MAX_LISTED}")


@pytest.mark.parametrize(
    ("address", "path"),
    [
        (f"{BELOW}/install", "install"),
        (f"{BELOW}/install/?page=2#part", "install/?page=2"),
        ("https://DOCS.example.org:443/guide/a", "a"),
        (f"{BELOW}/gr\u00fcn und blau", "gr%C3%BCn%20und%20blau"),
        (f"{BELOW}/a..b", "a..b"),
        # The page of the link itself, and what lies beside it.
        (f"{BELOW}/", None),
        (BELOW, None),
        (f"{BELOW}-old/install", None),
        ("https://docs.example.org/prices", None),
        ("http://docs.example.org/guide/a", None),
        ("https://docs.example.org:8443/guide/a", None),
        ("https://other.example/guide/a", None),
        ("https://name@docs.example.org/guide/a", None),
        ("https://docs.example.org:port/guide/a", None),
        # A server can read each of these as a way out.
        (f"{BELOW}/../prices", None),
        (f"{BELOW}/%2e%2e/prices", None),
        (f"{BELOW}/.%2E/prices", None),
        (f"{BELOW}/..;a/prices", None),
        (f"{BELOW}/a\\b", None),
        (f"{BELOW}/a%2Fb", None),
        (f"{BELOW}/a%5cb", None),
        # It would tell the query of the link.
        (f"{BELOW}/a?page=2&word=hidden", None),
    ],
)
def test_what_lies_below_a_link(address: str, path: str | None) -> None:
    assert path_below(address, GUIDE) == path


@pytest.mark.parametrize(
    ("link", "address", "path"),
    [
        ("http://docs.example.org/guide", f"{BELOW}/a", "a"),
        ("http://docs.example.org:80/guide", f"{BELOW}/a", "a"),
        ("http://docs.example.org/guide", "http://docs.example.org/guide/a", "a"),
        # The same rules hold there.
        ("http://docs.example.org/guide", "https://docs.example.org/prices", None),
        ("http://docs.example.org/guide", "https://other.example/guide/a", None),
        ("http://docs.example.org/guide", f"{BELOW}/%2e%2e/prices", None),
        ("http://docs.example.org/guide", "https://a@docs.example.org/guide/a", None),
        # Another port is another service, and nothing leads back to http.
        (
            "http://docs.example.org/guide",
            "https://docs.example.org:8443/guide/a",
            None,
        ),
        ("http://docs.example.org:8080/guide", f"{BELOW}/a", None),
        (BELOW, "http://docs.example.org/guide/a", None),
    ],
)
def test_a_link_with_http_has_the_encrypted_pages_below_it(
    link: str, address: str, path: str | None
) -> None:
    assert path_below(address, link) == path


def test_everything_of_a_host_lies_below_its_first_page() -> None:
    for link in ("https://docs.example.org", "https://docs.example.org/"):
        assert path_below("https://docs.example.org/a/b", link) == "a/b"


def test_a_page_below_is_listed_once_with_its_words() -> None:
    found = pages_below(
        [
            Target(f"{BELOW}/a"),
            Target(f"{BELOW}/a", " The\n first  one "),
            Target(f"{BELOW}/a", "Another"),
            Target(f"{BELOW}/{'b' * 600}", "Too long"),
            Target(f"{BELOW}/c", "word " * 100),
        ],
        GUIDE,
    )
    assert [(one.path, one.words[:13]) for one in found] == [
        ("a", "The first one"),
        ("c", "word word wor"),
    ]
    assert len(found[1].words) == 199


def test_the_links_of_a_page_are_found_in_its_menu_too() -> None:
    html = """
    <nav><a href="menu">In the <b>menu</b></a></nav>
    <a name="place">No link</a> <a href="one">One <a href=" /two?a=1&amp;b=2 ">Two</a>
    after <a href="https://[broken">Broken</a> <a href="mailto:a@example.org">Write</a>
    """
    assert targets_of_page(html, "https://docs.example.org/guide/") == (
        Target("https://docs.example.org/guide/menu", "In the menu"),
        Target("https://docs.example.org/guide/one", "One "),
        Target("https://docs.example.org/two?a=1&b=2", "Two"),
        Target("mailto:a@example.org", "Write"),
    )


@pytest.mark.parametrize(
    ("base", "first"),
    [("/other/", "other/one"), ("https://[broken", "guide/one")],
)
def test_a_page_can_say_from_where_its_links_count(base: str, first: str) -> None:
    html = f'<base href="{base}"><base href="/third/"><a href="one">One</a>'
    [found] = targets_of_page(html, "https://docs.example.org/guide/")
    assert found.address == f"https://docs.example.org/{first}"


def test_a_plain_text_names_whole_addresses() -> None:
    text = f"See {BELOW}/a, [b]({BELOW}/b) and <{BELOW}/c>. Not guide/d."
    found = [one.address for one in targets_of_text(text)]
    assert found == [f"{BELOW}/a", f"{BELOW}/b", f"{BELOW}/c"]
