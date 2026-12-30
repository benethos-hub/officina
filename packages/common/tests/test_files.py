"""The ending of a name says what a file is."""

from __future__ import annotations

import pytest

from benethos_officina_common.messaging.files import FileGroup, group_of, kind_of


@pytest.mark.parametrize(
    ("group", "names"),
    [
        (FileGroup.PICTURE, ("yard.png", "yard.JPG", "yard.jpeg", "plan.svg")),
        (FileGroup.DOCUMENT, ("offer.docx", "OFFER.PDF", "talk.pptx")),
        (FileGroup.TABLE, ("fees.xlsx", "fees.csv", "fees.tsv")),
        (FileGroup.TEXT, ("a.md", "a.json", "count.py", "page.html", "a.b.Txt")),
        (FileGroup.OTHER, ("all.zip", "film.mp4", "csv", "report")),
    ],
)
def test_a_file_belongs_to_one_group(group: FileGroup, names: tuple[str, ...]) -> None:
    assert [group_of(one) for one in names] == [group] * len(names)


def test_a_name_without_an_ending_is_of_no_known_kind() -> None:
    assert kind_of("csv") == "application/octet-stream"


@pytest.mark.parametrize(
    ("group", "names"),
    [
        (FileGroup.PICTURE, ("a.heic", "a.heif", "a.tif", "a.tiff", "a.bmp", "a.avif")),
        (FileGroup.DOCUMENT, ("a.doc", "a.odt", "a.rtf", "a.ppt", "a.odp")),
        (FileGroup.TABLE, ("a.xls", "a.ods")),
    ],
)
def test_a_group_has_files_that_nothing_here_reads(
    group: FileGroup, names: tuple[str, ...]
) -> None:
    assert [group_of(one) for one in names] == [group] * len(names)
    assert {kind_of(one) for one in names} == {"application/octet-stream"}
