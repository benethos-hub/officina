"""Find the pages below the address of a link that a page of it names.

A person names the address of a link, and an agent reads on below it alone. It gets no
address of such a page, but a name: the name of the link, a slash and the path below it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import SplitResult, quote, unquote, urlsplit

from benethos_officina_common.texts import is_page_address
from benethos_officina_worker.web.targets import Target

# The most pages that are listed of one page.
MAX_LISTED = 200
# The most characters of a name below the link, and of the words of a page for it.
_LONGEST_PATH = 500
_LONGEST_WORDS = 200
# What stays as it is in an address. Everything else is written as its bytes.
_KEPT = "/%:@!$&'()+*,;=~?"
_PORTS = {"http": 80, "https": 443}
# The scheme, the host, the port, and whether the address names a user.
_Place = tuple[str, str | None, int | None, bool]


@dataclass(frozen=True)
class PageBelow:
    """A page below the address of a link."""

    address: str
    # What stands in the address behind that of the link.
    path: str
    words: str


def pages_below(targets: Iterable[Target], link: str) -> list[PageBelow]:
    """Return the targets that lie below the address of a link, each of them once."""
    found: dict[str, PageBelow] = {}
    for one in targets:
        path = path_below(one.address, link)
        if path is None or len(path) > _LONGEST_PATH:
            continue
        address = _address(one.address)
        if not is_page_address(address):
            continue
        before = found.get(path)
        if before is None or not before.words:
            words = " ".join(one.words.split())[:_LONGEST_WORDS].rstrip()
            found[path] = PageBelow(address, path, words)
    return list(found.values())


def path_below(address: str, link: str) -> str | None:
    """Return what stands in an address behind that of a link, or ``None``.

    It is below when the scheme, the host and the port are the same, and its path goes
    on from the one of the link behind a slash. A link with http on port 80 also has
    below it what the same host gives with https on port 443. Many servers send on to
    that one.

    What a server could read as a way out of there is not below. Neither is an address
    with a part of the query of the link. No agent is told that query.
    """
    try:
        its, of_link = urlsplit(_address(address)), urlsplit(_address(link))
        place = _place(of_link)
        same = _place(its) in {place, _encrypted(place)}
    except ValueError:
        return None
    above = of_link.path.rstrip("/") + "/"
    rest = its.path.removeprefix(above)
    if not same or not its.path.startswith(above) or not rest or _leads_out(its.path):
        return None
    if set(its.query.split("&")) & set(of_link.query.split("&")) - {""}:
        return None
    return f"{rest}?{its.query}" if its.query else rest


def _address(address: str) -> str:
    """Write an address in plain letters, without what names a place in the page."""
    parts = urlsplit(address)
    return parts._replace(
        path=quote(parts.path, safe=_KEPT),
        query=quote(parts.query, safe=_KEPT),
        fragment="",
    ).geturl()


def _place(parts: SplitResult) -> _Place:
    """Return the scheme, the host and the port, and whether it names a user."""
    port = parts.port or _PORTS.get(parts.scheme)
    return parts.scheme, parts.hostname, port, "@" in parts.netloc


def _encrypted(place: _Place) -> _Place:
    """Return the place to which a server sends on for an encrypted connection."""
    scheme, host, port, names_user = place
    if (scheme, port) != ("http", 80):
        return place
    return "https", host, 443, names_user


def _leads_out(path: str) -> bool:
    lower = path.lower()
    if "\\" in path or "%2f" in lower or "%5c" in lower:
        return True
    # Some servers leave out what stands behind a semicolon.
    return any(unquote(one).partition(";")[0] == ".." for one in path.split("/"))
