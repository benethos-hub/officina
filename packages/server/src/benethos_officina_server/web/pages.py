"""Hand out the built pages of the web interface.

The files are read once, when the server starts. An address is only looked up among
them, so no request reaches the disk or leads out of the folder. Another build is handed
out after the next start.

The pages are the same for everybody and hold nothing that the server stores. They stand
in front of the sign-in, since a person signs in with them.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from mimetypes import MimeTypes
from pathlib import Path
from typing import Final

from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

# What a page may load and whom it may ask. So a text that got into a page as a part of
# it runs nothing and sends nothing to another place.
_POLICY: Final = "; ".join(
    (
        "default-src 'none'",
        "script-src 'self'",
        "worker-src 'self'",
        "style-src 'self'",
        "connect-src 'self'",
        # The icon and the secret for an app come as ``data:``. A picture that a person
        # is about to send has an address with ``blob:``, and so has a PDF in its frame.
        "img-src 'self' data: blob:",
        "frame-src blob:",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    )
)
# The build names these files with a hash of what is in them. Another content gets
# another name, so a browser can keep them for a year and never ask again.
_WITH_A_HASH: Final = re.compile(r"/assets/.+-[\w-]{8}\.\w+")
_KEPT: Final = "max-age=31536000, immutable"
# What Python knows by itself. The table of a machine can name another type for a
# script, and a browser does not run it then.
_TYPES: Final = MimeTypes()


class PagesError(Exception):
    """The folder holds no built pages, or it cannot be read."""


@dataclass(frozen=True)
class BuiltFile:
    """One file of the build, as it is handed out."""

    content: bytes
    media_type: str
    headers: Mapping[str, str]


# The files of the build, each under its address.
Pages = Mapping[str, BuiltFile]


def read_pages(folder: Path) -> Pages:
    """Return the files that the build left in a folder."""
    try:
        if not (folder / "index.html").is_file() or not (folder / "assets").is_dir():
            raise PagesError(
                f"The folder {folder} holds no built pages. They are index.html and the"
                " folder assets, as the command npm run build makes them."
            )
        inside = folder.resolve()
        files = {
            f"/{file.relative_to(folder).as_posix()}": file.read_bytes()
            for file in folder.rglob("*")
            # A link can lead to another place of the machine.
            if file.is_file() and file.resolve().is_relative_to(inside)
        }
    except OSError as error:
        raise PagesError(
            f"The folder {folder} of the pages cannot be read: {type(error).__name__}."
        ) from None
    built = {address: _built(address, content) for address, content in files.items()}
    # The page has one address. A browser keeps to itself what stands behind the ``#``.
    built["/"] = built.pop("/index.html")
    return built


def _built(address: str, content: bytes) -> BuiltFile:
    headers = {"Content-Security-Policy": _POLICY}
    # Without this header ``OwnHeaders`` adds the one that lets a browser keep nothing.
    if _WITH_A_HASH.fullmatch(address):
        headers["Cache-Control"] = _KEPT
    media_type = _TYPES.guess_type(address)[0] or "application/octet-stream"
    return BuiltFile(content, media_type, headers)


class BuiltPages:
    """Answers every address beside those of the API."""

    def __init__(self, app: ASGIApp, pages: Pages) -> None:
        self._app = app
        self._pages = pages

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not _is_of_the_api(scope["path"]):
            await self._answer(scope)(scope, receive, send)
        else:
            await self._app(scope, receive, send)

    def _answer(self, scope: Scope) -> Response:
        file = self._pages.get(scope["path"])
        if file is None:
            return PlainTextResponse("There is no page at this address.", 404)
        if scope["method"] not in {"GET", "HEAD"}:
            return PlainTextResponse(
                "A page is only read.", 405, {"Allow": "GET, HEAD"}
            )
        return Response(file.content, 200, file.headers, file.media_type)


def _is_of_the_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")
