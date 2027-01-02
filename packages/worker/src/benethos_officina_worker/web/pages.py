"""Fetch a page of the web, without a way into the network around the worker.

A page that a person marked as inside is the exception. Its address may lead there.

This is the only module that uses the guarded download of the framework, and the look at
an address that belongs to it. It
refuses an address inside a network, also when a name leads to one, and
connects to the address that it has checked. The module it lies in is marked
as private, so a release can change it. When it is missing no page is read.
"""

from __future__ import annotations

import asyncio
import codecs
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib import import_module
from typing import Any
from urllib.parse import urldefrag, urlsplit

import httpx2

from benethos_officina_worker.shared.caller import CALLER
from benethos_officina_worker.web.below import path_below
from benethos_officina_worker.web.targets import (
    Target,
    targets_of_page,
    targets_of_text,
)
from benethos_officina_worker.web.text import lines_of_page, lines_of_text

# How long a page may take, in seconds, and how large it may be, in bytes.
_WITHIN = 15
_MOST_BYTES = 2_000_000
# How many times a page may send on to another address of the same host.
_MOST_HOPS = 3
_HTML = frozenset({"", "text/html", "application/xhtml+xml"})
_OTHER_TEXT = frozenset({"application/json", "application/xml"})
# The signs that count as the dot at the end of a host. Other scripts have their own.
_DOTS = (".", "\u3002", "\uff0e", "\uff61")
# Sets of letters that take minutes for a large page. The server of a page names the
# set, and no limit of time stops the decoding.
_SLOW = frozenset({"punycode", "idna"})


class PageError(Exception):
    """A page is not read. The text says why, in words for the model."""


@dataclass(frozen=True)
class Checked:
    """Where an address of the web leads, after it was looked at."""

    host: str
    port: int
    # All addresses of the host, each of them checked. A name can lead somewhere else a
    # moment later. A container often reaches only some of them.
    ips: tuple[str, ...]


@dataclass(frozen=True)
class Page:
    address: str
    lines: list[str]
    # Where its links lead, in the order of the page.
    targets: tuple[Target, ...] = ()


def without_mark(address: str) -> str:
    """Return an address without the part that names a place in the page."""
    return urldefrag(address.strip()).url


async def fetch(
    address: str, *, inside: bool = False, below: str | None = None
) -> Page:
    """Fetch a page and return its text, or raise ``PageError``.

    With ``inside`` the address may lead inside a network. An address at which the
    machines of a cloud provider get their credentials is refused all the same.
    ``below`` is the address of a link. The page then lies below it, and so does each
    address to which it sends on.
    """
    download = _guarded_download()
    last = address

    def look_at(request: Any) -> None:
        """Look at each address before it is asked. The guard has passed it."""
        nonlocal last
        _refuse_way_on(address, request.url, inside=inside, below=below)
        last = request.url

    # Refused before the guard asks where its host leads.
    _host(address)
    _port(address)

    try:
        async with asyncio.timeout(_WITHIN):
            response = await download(
                address,
                allow_local=inside,
                timeout=_WITHIN,
                max_bytes=_MOST_BYTES,
                max_redirects=_MOST_HOPS,
                headers={
                    "User-Agent": CALLER,
                    "Accept": "text/html, text/plain;q=0.9",
                },
                per_request_headers=look_at,
            )
        # A large page takes a while. The worker does other things meanwhile.
        lines, targets = await asyncio.to_thread(_read, response, last)
    except PageError:
        raise
    except TimeoutError:
        raise PageError(f"It did not come within {_WITHIN} seconds.") from None
    except httpx2.HTTPStatusError as error:
        status = error.response.status_code
        raise PageError(f"Its server answered with status {status}.") from None
    except ValueError as error:
        # The guard says what it refuses. The rest of its text is for a programmer.
        raise PageError(f"{str(error).split('. ')[0][:300]}.") from None
    except Exception as error:
        raise PageError(f"It failed: {type(error).__name__}.") from None
    if not lines:
        raise PageError("It holds no text. A script may build it in the browser.")
    return Page(last, lines, targets)


def _refuse_way_on(
    address: str, target: str, *, inside: bool, below: str | None
) -> None:
    """Raise ``PageError`` when a page may not send on from an address to another."""
    if _host(target) != _host(address):
        raise PageError(
            f"It sends on to another host, to {target[:300]}. That one is not followed."
        )
    # Inside a network another port is another service.
    port = _port(address)
    if inside and _port(target) not in {port, _secure(port)}:
        raise PageError("It sends on to another port. That one is not followed.")
    if below is not None and path_below(target, below) is None:
        raise PageError(
            "It sends on to a place that is not below the address of the link. That one"
            " is not followed."
        )


async def checked(address: str, *, inside: bool = False) -> Checked:
    """Look where an address leads, for a program that connects by itself.

    What ``fetch`` refuses is refused here too, with ``PageError``.
    """
    _host(address)
    try:
        guard = import_module("pydantic_ai._ssrf")
        check, find = guard.validate_and_resolve_url, guard.resolve_hostname
    except (ImportError, AttributeError):
        raise PageError("This worker has no safe way to look at it.") from None
    try:
        async with asyncio.timeout(_WITHIN):
            found = await check(address, inside)
            ips = tuple([_bracketed(ip) for ip in await find(found.hostname)])
            for ip in ips:
                await check(f"http://{ip}/", inside)
    except TimeoutError:
        raise PageError(f"Its host did not come within {_WITHIN} seconds.") from None
    except ValueError as error:
        raise PageError(f"{str(error).split('. ')[0][:300]}.") from None
    except OSError as error:
        raise PageError(f"It failed: {type(error).__name__}.") from None
    return Checked(found.hostname, found.port, ips)


def _bracketed(ip: str) -> str:
    return f"[{ip}]" if ":" in ip else ip


def _guarded_download() -> Callable[..., Awaitable[httpx2.Response]]:
    try:
        download: Callable[..., Awaitable[httpx2.Response]] = import_module(
            "pydantic_ai._ssrf"
        ).safe_download
    except (ImportError, AttributeError):
        raise PageError("This worker has no safe way to fetch a page.") from None
    return download


def _host(address: str) -> str:
    try:
        parts = urlsplit(address)
        host = parts.hostname
    except ValueError:
        raise PageError("The address is not valid.") from None
    if parts.scheme not in {"http", "https"} or not host:
        raise PageError("The address is none of the web.")
    if parts.username is not None or parts.password is not None:
        raise PageError("The address holds a name or a password.")
    # The guard drops such a dot. A program that gets the address with it would then
    # look the name up itself, and not ask the address that was checked.
    if host.endswith(_DOTS):
        raise PageError("The host ends with a dot. Write the address without it.")
    return host


def _port(address: str) -> int:
    parts = urlsplit(address)
    try:
        return parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise PageError("The address is not valid.") from None


def _secure(port: int) -> int:
    """Return the port to which a server sends on for an encrypted connection."""
    return 443 if port == 80 else port


def _read(
    response: httpx2.Response, address: str
) -> tuple[list[str], tuple[Target, ...]]:
    """Return the lines of a page and where its links lead."""
    kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if kind not in _HTML | _OTHER_TEXT and not kind.startswith("text/"):
        raise PageError(f"It is no text but {kind[:100]}.")
    try:
        name = codecs.lookup(response.encoding or "utf-8").name
        text = response.content.decode("utf-8" if name in _SLOW else name, "replace")
    except (LookupError, UnicodeError):
        raise PageError("Its letters cannot be read.") from None
    if kind in _HTML:
        return lines_of_page(text), targets_of_page(text, address)
    return lines_of_text(text), targets_of_text(text)
