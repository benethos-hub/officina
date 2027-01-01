"""Return the text of an Excel table, so that an agent can name each cell."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import date, datetime, time
from io import BytesIO
from typing import Any, Final

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet._read_only import ReadOnlyWorksheet

from benethos_officina_worker.reading.program.answers import Document
from benethos_officina_worker.reading.program.texts import Room, in_one_line

# As many digits as Excel shows. With all of them 0.1 + 0.2 would look strange.
_DIGITS: Final = 15
# So many characters are kept for each sheet after a long one.
_KEPT: Final = 20_000


def read(content: bytes) -> tuple[Document, str]:
    """Return the text of a workbook, or raise what the library raises."""
    # The library gives the stored values or the formulas, so it reads twice.
    values = load_workbook(BytesIO(content), read_only=True, data_only=True)
    formulas = load_workbook(BytesIO(content), read_only=True)
    room, lines = Room(), list[str]()
    names = values.sheetnames
    for number, name in enumerate(names, 1):
        heading = f"[Sheet {number} of {len(names)}: {in_one_line(name)}"
        most = max(room.characters - _KEPT * (len(names) - number), _KEPT)
        lines += room.fill(_sheet(values, formulas, name, heading), most)
    return Document("excel", len(names), room.cut), "\n".join(lines)


def _sheet(
    values: Workbook, formulas: Workbook, name: str, heading: str
) -> Iterator[str]:
    # The stubs of the library take every sheet for one of cells. A chart is none.
    sheet: object = values[name]
    written: object = formulas[name]
    if not (
        isinstance(sheet, ReadOnlyWorksheet) and isinstance(written, ReadOnlyWorksheet)
    ):
        yield f"{heading}. It is a chart.]"
        return
    hidden = "" if sheet.sheet_state == "visible" else ". It is hidden."
    yield f"{heading}{hidden}]"
    # Some programs write a wrong size of the sheet into the file.
    sheet.reset_dimensions()
    written.reset_dimensions()
    is_empty = True
    try:
        for number, pair in enumerate(zip(sheet, written, strict=False), 1):
            if cells := _cells(*pair):
                is_empty = False
                yield " | ".join([f"row {number}", *cells])
    except Exception:
        # What came before is right, and so are the other sheets.
        yield "[What comes after this in the sheet cannot be read.]"
    else:
        if is_empty:
            yield "[This sheet is empty.]"


def _cells(row: Sequence[Any], formulas: Sequence[Any]) -> list[str]:
    """Return each cell of a row that holds something, after its letter."""
    cells = []
    for number, (cell, formula) in enumerate(zip(row, formulas, strict=False), 1):
        value = cell.value
        # A formula that came to an empty text is no formula without a value.
        if value is None and cell.data_type != "str":
            value = formula.value
        if text := _shown(value):
            cells.append(f"{get_column_letter(number)}: {text}")
    return cells


def _shown(value: Any) -> str:
    """Return a value as a person reads it."""
    match value:
        case None:
            return ""
        case bool():
            return str(value).upper()
        case float():
            return f"{value:.{_DIGITS}g}"
        case datetime() if value.time() == time():
            return value.date().isoformat()
        case datetime():
            return value.isoformat(" ")
        case date() | time():
            return value.isoformat()
    # A formula for several cells is no text itself.
    return in_one_line(str(getattr(value, "text", value)))
