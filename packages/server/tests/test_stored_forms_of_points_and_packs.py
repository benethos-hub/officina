"""What a database holds of points and packs today can be read tomorrow.

The evidence of a point and what a pack left out are stored as lists, and each entry is
read with a class of today. The examples hold every field and value of these, as the
database holds them.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from benethos_officina_common.messaging.memory import Evidence
from benethos_officina_common.messaging.packs import LeftOut
from benethos_officina_server.data.storage import memory, packs
from benethos_officina_server.shared.packs import StoredPack

CANNOT_BE_READ = (
    "A database of today can hold this, and the server cannot read it any more."
    " Give a new field a default. After any other change raise the revision in"
    " migrations/versions/first_tables.py, and take out of the examples what is gone."
)
IN_NO_EXAMPLE = (
    "This is new and stands in no example, so nobody would notice when it goes away"
    " again. Add it to the examples. That alone needs no new revision of the tables."
)

# The column points.evidence.
EVIDENCE = [
    {"sort": "file", "text": "notes.txt"},
    {"sort": "commit", "text": "0123456789012345678901234567890123456789"},
    {"sort": "run", "text": "7"},
    {"sort": "words", "text": "Keep it short."},
]
# The column repository_packs.left_out.
LEFT_OUT = [
    {"path": "vendor/library", "what": "repository"},
    {"path": "notes", "what": "link"},
    {"path": "a:b", "what": "unsafe_name"},
]


def _pack_with(left_out: list[dict[str, str]]) -> dict[str, Any]:
    """A row of a pack. Only what is read with a class of its own holds something."""
    row = {one.name: None for one in dataclasses.fields(StoredPack)}
    row |= {"wanted_kind": None, "wanted_name": None}
    return row | {"state": "ready", "left_out": left_out}


def test_the_stored_evidence_of_a_point_can_be_read() -> None:
    try:
        read = memory._evidence(EVIDENCE)
    except ValidationError as error:
        pytest.fail(f"{CANNOT_BE_READ} {error}", pytrace=False)
    assert [one.model_dump() for one in read] == EVIDENCE


def test_what_a_stored_pack_left_out_can_be_read() -> None:
    try:
        read = packs._stored(_pack_with(LEFT_OUT)).left_out
    except ValidationError as error:
        pytest.fail(f"{CANNOT_BE_READ} {error}", pytrace=False)
    assert [one.model_dump() for one in read] == LEFT_OUT


@pytest.mark.parametrize(
    ("form", "examples"),
    [(Evidence, EVIDENCE), (LeftOut, LEFT_OUT)],
    ids=["evidence", "left_out"],
)
def test_the_examples_hold_every_field_and_value(
    form: type[BaseModel], examples: list[dict[str, str]]
) -> None:
    held = {name for one in examples for name in one}
    held |= {f"{name}: {value}" for one in examples for name, value in one.items()}
    fields = form.model_json_schema()["properties"]
    known = set(fields)
    for name, part in fields.items():
        known |= {f"{name}: {value}" for value in part.get("enum", [])}
    new = sorted(known - held)
    if new:
        pytest.fail(f"{IN_NO_EXAMPLE} {new}", pytrace=False)
