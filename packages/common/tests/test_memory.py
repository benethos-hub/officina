"""A point is a record with a limit, and a request to the memory has one form."""

from __future__ import annotations

import json

import pytest

from benethos_officina_common.messages import ContractError, from_bytes, to_bytes
from benethos_officina_common.messaging.memory import (
    MAX_EVIDENCE,
    MAX_NOTE,
    MAX_POINT,
    AskMemory,
    MarkPoint,
    PointKind,
    WriteNote,
)

ASKED = {
    "agent_id": "11111111-1111-4111-8111-111111111111",
    "turn": 1,
    "step": 2,
    "call_id": "a",
}


def _mark(**fields: object) -> bytes:
    request = {
        "kind": "mark_point",
        "point_kind": "fact",
        "text": "The fee is rounded up.",
        "reason": "",
        "evidence": [{"sort": "file", "text": "fees.py:12"}],
        "corrects": None,
        "line": "",
    }
    return json.dumps(ASKED | {"request": request | fields}).encode()


def test_a_point_is_read_as_it_was_sent() -> None:
    call = from_bytes(AskMemory, _mark())
    assert isinstance(call.request, MarkPoint)
    assert call.request.point_kind == PointKind.FACT
    assert from_bytes(AskMemory, to_bytes(call)) == call


@pytest.mark.parametrize(
    "fields",
    [
        {"text": ""},
        {"text": "a" * (MAX_POINT + 1)},
        {"point_kind": "thought"},
        {"evidence": [{"sort": "file", "text": "a.py"}] * (MAX_EVIDENCE + 1)},
        {"evidence": [{"sort": "guess", "text": "a.py"}]},
        {"corrects": 0},
    ],
)
def test_a_point_past_a_limit_is_refused(fields: dict[str, object]) -> None:
    with pytest.raises(ContractError):
        from_bytes(AskMemory, _mark(**fields))


def test_a_note_can_be_longer_than_another_point() -> None:
    def note(size: int) -> bytes:
        request = {"kind": "write_note", "text": "a" * size}
        return json.dumps(ASKED | {"request": request}).encode()

    call = from_bytes(AskMemory, note(MAX_NOTE))
    assert isinstance(call.request, WriteNote)
    with pytest.raises(ContractError):
        from_bytes(AskMemory, note(MAX_NOTE + 1))
