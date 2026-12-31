"""Find out what a file is, and prepare it."""

from __future__ import annotations

import json
import re
import sys
import zipfile
from contextlib import redirect_stdout
from dataclasses import asdict
from io import BytesIO
from typing import Final

from benethos_officina_worker.reading.program.answers import (
    Answer,
    Document,
    Refused,
    RefusedError,
)
from benethos_officina_worker.reading.program.kinds import (
    ARCHIVE,
    OLDER,
    is_pdf,
    is_picture,
)

# How large the parts of a document may be together when they are unpacked.
MOST_UNPACKED: Final = 200_000_000

# In this file a document names the kinds of its parts.
_PARTS: Final = "[Content_Types].xml"
_WORD: Final = re.compile(rb"\b(wordprocessingml|ms-word)\.[\w.]+\.main\+xml\b")
_EXCEL: Final = re.compile(rb"\b(spreadsheetml|ms-excel)\.[\w.]+\.main\+xml\b")
_WITH_PASSWORD: Final = "EncryptedPackage".encode("utf-16-le")


def main() -> None:
    """Read a file from the input. Write a line of JSON and what follows it.

    A second argument of the program is the page of a PDF that is to be drawn.
    """
    page = int(sys.argv[2]) if len(sys.argv) > 2 else None
    content = sys.stdin.buffer.read()
    # A library that prints something must not reach the answer.
    with redirect_stdout(sys.stderr):
        answer, data = prepared(content, page)
    sys.stdout.buffer.write(json.dumps(asdict(answer)).encode() + b"\n" + data)


def prepared(content: bytes, page: int | None = None) -> tuple[Answer, bytes]:
    """Return what is to be said about a file, and what an agent gets of it.

    With ``page`` that is a picture of this page of a PDF.
    """
    try:
        return _prepared(content, page)
    except RefusedError as error:
        return Refused(error.reason, error.pages), b""
    except ImportError:
        return Refused("library"), b""
    except MemoryError:
        return Refused("too_large"), b""
    except Exception:
        # The file decides what goes wrong in a library.
        return Refused("broken"), b""


def _prepared(content: bytes, page: int | None) -> tuple[Answer, bytes]:
    """Look at the content. The name of a file can say something else.

    Each library is loaded when it is needed. Without one the others still work.
    """
    if page is not None:
        from benethos_officina_worker.reading.program import pages

        return pages.drawn(content, page)
    if is_picture(content):
        from benethos_officina_worker.reading.program import pictures

        return pictures.prepared(content)
    answer, text = _document(content)
    return answer, text.encode()


def _document(content: bytes) -> tuple[Document, str]:
    if content.startswith(ARCHIVE):
        return _unpacked(content)
    if is_pdf(content):
        from benethos_officina_worker.reading.program import pdf

        return pdf.read(content)
    with_password = content.startswith(OLDER) and _WITH_PASSWORD in content
    raise RefusedError("password" if with_password else "unknown")


def _unpacked(content: bytes) -> tuple[Document, str]:
    """Return the text of a document that is an archive of several files."""
    with zipfile.ZipFile(BytesIO(content)) as archive:
        if _PARTS not in archive.namelist():
            raise RefusedError("unknown")
        # Python unpacks no more of a file than the archive names here.
        if sum(one.file_size for one in archive.infolist()) > MOST_UNPACKED:
            raise RefusedError("too_large")
        kinds = archive.read(_PARTS)
    if _WORD.search(kinds):
        from benethos_officina_worker.reading.program import word

        return word.read(content)
    if _EXCEL.search(kinds):
        from benethos_officina_worker.reading.program import excel

        return excel.read(content)
    raise RefusedError("unknown")
