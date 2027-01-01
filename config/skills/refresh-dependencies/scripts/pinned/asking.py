"""Ask the public sources for versions, and no other place.

A file of a repository names what is asked for, never where. The hosts stand here. A
proxy, a password or a token that the machine knows is not used.
"""

from __future__ import annotations

import json
import ssl
import time
import urllib.request
import zlib
from collections import Counter
from collections.abc import Callable, Hashable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException, HTTPMessage
from threading import Lock
from typing import IO, Any, Final, TypeVar
from urllib.error import HTTPError
from urllib.parse import urlsplit

T = TypeVar("T", bound=Hashable)
R = TypeVar("R")

HOSTS: Final = frozenset(
    {
        "api.osv.dev",
        "auth.docker.io",
        "endoflife.date",
        "ghcr.io",
        "github.com",
        "mcr.microsoft.com",
        "pypi.org",
        "quay.io",
        "registry-1.docker.io",
        "registry.npmjs.org",
    }
)
# A command of an agent ends after 300 seconds. What was found until then has to be
# printed.
SECONDS: Final = 200
_SECONDS_OF_ONE: Final = 30
_SECONDS_OF_SILENCE: Final = 10
_AT_A_TIME: Final = 20
_MOST_BYTES: Final = 40_000_000
_PAUSE: Final = 1.0
_BUSY: Final = 429
_UNKNOWN: Final = {
    401: "does not know it or does not show it to everybody",
    403: "does not know it or does not show it to everybody",
    404: "does not know it",
    410: "does not know it",
}
# So often in a row a host can fail before nobody asks it any more.
_MOST_FAILURES: Final = 3
_HEADERS: Final = {
    "User-Agent": "refresh-dependencies/1.0",
    "Accept-Encoding": "gzip",
}


class NoAnswerError(Exception):
    """A source gave no usable answer. The text says why, in words of this program."""


class UnknownError(NoAnswerError):
    """A source does not know what it was asked for."""


class _FailedError(NoAnswerError):
    """A host cannot be reached, does not go on or is in trouble. It is asked again."""


@dataclass(frozen=True)
class Answer:
    """What a source answered."""

    host: str
    headers: HTTPMessage
    content: bytes

    def data(self) -> Any:
        """Return the content as it stands in JSON, or raise ``NoAnswerError``."""
        try:
            return json.loads(self.content)
        except (ValueError, RecursionError):
            raise NoAnswerError(f"{self.host} answered something unreadable") from None


class _SameHost(urllib.request.HTTPRedirectHandler):
    """Follows a source that sends on, as long as that stays on its own host."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        there, here = urlsplit(newurl), urlsplit(req.full_url)
        if (there.scheme, there.netloc) != (here.scheme, here.netloc):
            raise NoAnswerError(f"{here.hostname} sends on to another host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Asking:
    """Asks several sources at a time and ends by itself."""

    def __init__(
        self, web: urllib.request.BaseHandler | None = None, seconds: float = SECONDS
    ) -> None:
        self._ends = time.monotonic() + seconds
        # The handlers that come with Python would also use a proxy and open a file.
        self._opener = urllib.request.OpenerDirector()
        for handler in (
            web or urllib.request.HTTPSHandler(context=ssl.create_default_context()),
            urllib.request.HTTPDefaultErrorHandler(),
            urllib.request.HTTPErrorProcessor(),
            _SameHost(),
        ):
            self._opener.add_handler(handler)
        self._lock = Lock()
        self._failures: Counter[str] = Counter()
        self._asked = self._answered = False

    @property
    def is_silent(self) -> bool:
        """Say whether something was asked and not one source answered."""
        return self._asked and not self._answered

    def ask(
        self,
        url: str,
        *,
        accept: str = "application/json",
        token: str = "",
        body: Any = None,
        only_head: bool = False,
    ) -> Answer:
        """Return the answer of a source, or raise ``NoAnswerError``."""
        host = urlsplit(url).hostname or ""
        if not url.startswith(f"https://{host}/") or host not in HOSTS:
            raise NoAnswerError("it is no public source that this program knows")
        headers = _HEADERS | {"Accept": accept}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        content = None if body is None else json.dumps(body).encode()
        if content is not None:
            headers["Content-Type"] = "application/json"
        method = "HEAD" if only_head else None
        request = urllib.request.Request(url, content, headers, method=method)
        try:
            return self._answer(request, host)
        except _FailedError:
            time.sleep(_PAUSE)
            return self._answer(request, host)

    def many(
        self, ask: Callable[[T], R], those: Iterable[T]
    ) -> tuple[dict[T, R], dict[T, NoAnswerError]]:
        """Ask for several things. Return the answers, and why some have none."""
        answers: dict[T, R] = {}
        missing: dict[T, NoAnswerError] = {}
        with ThreadPoolExecutor(_AT_A_TIME) as pool:
            asked = {one: pool.submit(ask, one) for one in dict.fromkeys(those)}
        for one, answer in asked.items():
            try:
                answers[one] = answer.result()
            except NoAnswerError as error:
                missing[one] = error
        return answers, missing

    def _answer(self, request: urllib.request.Request, host: str) -> Answer:
        left = self._ends - time.monotonic()
        if left <= 0:
            raise NoAnswerError(f"there was no time left for {host}")
        if self._failures[host] >= _MOST_FAILURES:
            raise NoAnswerError(f"{host} failed several times and was asked no more")
        failed, why = True, f"{host} did not answer"
        try:
            timeout = min(left, _SECONDS_OF_SILENCE)
            with self._opener.open(request, timeout=timeout) as response:
                content = self._content(response, host, min(left, _SECONDS_OF_ONE))
                failed = False
                return Answer(host, response.headers, content)
        except HTTPError as error:
            error.close()
            failed = error.code >= 500 or error.code == _BUSY
            if error.code in _UNKNOWN:
                raise UnknownError(f"{host} {_UNKNOWN[error.code]}") from None
            why = f"{host} answered with the error {error.code}"
        except (OSError, HTTPException, zlib.error):
            pass
        finally:
            with self._lock:
                self._failures[host] = self._failures[host] + 1 if failed else 0
                self._asked, self._answered = True, self._answered or not failed
        raise (_FailedError if failed else NoAnswerError)(why)

    def _content(self, response: Any, host: str, seconds: float) -> bytes:
        """Return the content, unpacked. It has a limit in size and in time."""
        packed = response.headers.get("Content-Encoding", "") == "gzip"
        unpacking = zlib.decompressobj(zlib.MAX_WBITS | 16) if packed else None
        content, ends = bytearray(), time.monotonic() + seconds
        while piece := response.read1(1 << 16):
            room = _MOST_BYTES + 1 - len(content)
            content += unpacking.decompress(piece, room) if unpacking else piece
            if len(content) > _MOST_BYTES:
                raise NoAnswerError(f"{host} answered more than can be read")
            if time.monotonic() > ends:
                raise TimeoutError
        return bytes(content)
