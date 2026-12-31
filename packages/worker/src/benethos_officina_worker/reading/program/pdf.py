"""Return the text of a PDF, page by page."""

from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO

from pypdf import PageObject, PdfReader

from benethos_officina_worker.reading.program.answers import Document, RefusedError
from benethos_officina_worker.reading.program.texts import Room


def read(content: bytes) -> tuple[Document, str]:
    """Return the text of a PDF, or raise what the library raises."""
    reader = PdfReader(BytesIO(content))
    # Many files have an empty password. Everybody can open them.
    if reader.is_encrypted and not reader.decrypt(""):
        raise RefusedError("password")
    pages = _Pages(reader)
    room = Room()
    text = "\n".join(room.fill(pages.texts()))
    if not pages.have_text:
        raise RefusedError("scan", len(reader.pages))
    empty = tuple(pages.without_text)
    return Document("pdf", len(reader.pages), room.cut, empty), text


class _Pages:
    """The pages of a PDF. ``have_text`` says whether one so far had a text."""

    def __init__(self, reader: PdfReader) -> None:
        self._reader = reader
        self.have_text = False
        self.without_text: list[int] = []

    def texts(self) -> Iterator[str]:
        total = len(self._reader.pages)
        for number, page in enumerate(self._reader.pages, 1):
            yield f"[Page {number} of {total}]"
            yield self._text_of(page, number)
        if fields := self._fields():
            self.have_text = True
            yield "[What was filled into the fields of this form]"
            yield from fields

    def _text_of(self, page: PageObject, number: int) -> str:
        try:
            text = page.extract_text()
        except Exception:
            # The others can still be read.
            return "[This page cannot be read.]"
        if not text.strip():
            self.without_text.append(number)
            return "[This page holds no text. It can hold a picture.]"
        self.have_text = True
        return text

    def _fields(self) -> list[str]:
        """Return the fields of a form that hold something. No page shows them."""
        try:
            fields = self._reader.get_fields() or {}
        except Exception:
            return []
        found = {name: field.value for name, field in fields.items()}
        return [f"{name}: {value}" for name, value in found.items() if value]
