"""Draw a page of a PDF, so that a model can look at it."""

from __future__ import annotations

from contextlib import closing
from typing import Final

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image

from benethos_officina_worker.reading.program import pictures
from benethos_officina_worker.reading.program.answers import Picture, RefusedError

# In points, of which 72 make an inch. No paper is 35 metres long.
LONGEST_PAGE: Final = 100_000


def drawn(content: bytes, number: int) -> tuple[Picture, bytes]:
    """Return a page as a picture, or raise what the library raises."""
    with closing(_opened(content)) as document:
        count = len(document)
        if not 1 <= number <= count:
            raise RefusedError("no_page", count)
        # Without this the page lacks what was filled into the fields of a form.
        document.init_forms()
        with closing(document[number - 1]) as page:
            picture = _drawn(page)
    kind, data = pictures.written(picture, as_photo=False)
    return Picture(kind, picture.size, picture.size, turned=False, pages=count), data


def _opened(content: bytes) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(content)
    except pdfium.PdfiumError as error:
        if error.err_code == pdfium_c.FPDF_ERR_PASSWORD:
            raise RefusedError("password") from None
        raise


def _drawn(page: pdfium.PdfPage) -> Image.Image:
    """Draw a page as large as a model takes a picture.

    The file says how large the paper is. That decides on the shape alone.
    """
    width, height = page.get_size()
    if not (0 < width <= LONGEST_PAGE and 0 < height <= LONGEST_PAGE):
        raise RefusedError("page_size")
    longer = max(width, height)
    more = 2 * pictures.LONGEST_SIDE / longer
    size = pictures.fitting(max(1, round(width * more)), max(1, round(height * more)))
    bitmap = page.render(scale=max(size) / longer)
    with closing(bitmap):
        picture: Image.Image = bitmap.to_pil().convert("RGB")
    # The library rounds in its own way.
    return picture if picture.size == size else picture.resize(size)
