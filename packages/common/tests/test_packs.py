"""A pack of a repository travels in parts of a fixed length."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from benethos_officina_common.messages import from_bytes, to_bytes
from benethos_officina_common.messaging.files import FILE_PART
from benethos_officina_common.messaging.packs import LeftOut, SavePackPart
from given_messages import given


def _part(**fields: Any) -> SavePackPart:
    known: dict[str, Any] = {
        "pack": uuid4(),
        "attempt": 1,
        "commit": "a" * 40,
        "branch": "main",
        "committed_at": datetime(2026, 12, 31, tzinfo=UTC),
        "left_out": (LeftOut(path="lib", what="repository"),),
        "size": FILE_PART + 3,
        "number": 2,
        "content": b"end",
    }
    return given(SavePackPart, **known | fields)


def test_a_part_arrives_as_it_was_sent() -> None:
    part = _part(branch=None)
    assert from_bytes(SavePackPart, to_bytes(part)) == part


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"number": 3}, "no such part"),
        ({"content": b"e"}, "another length"),
        ({"number": 1}, "another length"),
        ({"size": 0}, "greater than"),
    ],
)
def test_a_part_that_does_not_fit_is_refused(
    fields: dict[str, Any], reason: str
) -> None:
    with pytest.raises(ValidationError, match=reason):
        _part(**fields)
