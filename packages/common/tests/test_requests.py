"""The request to open a run and both answers survive the way to bytes."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_xt_common.events import ContractError
from agent_xt_common.requests import (
    OpenRun,
    OpenRunAnswer,
    RunOpened,
    RunRefused,
    answer_from_bytes,
    answer_to_bytes,
    request_from_bytes,
    request_to_bytes,
)
from agent_xt_common.texts import MAX_TEXT


def test_a_request_survives_the_way_to_bytes_and_back() -> None:
    request = OpenRun(task="Read the file and sum it up.")
    assert request_from_bytes(request_to_bytes(request)) == request


@pytest.mark.parametrize(
    "answer", [RunOpened(run_id=uuid4()), RunRefused(reason="No more runs today.")]
)
def test_an_answer_survives_the_way_to_bytes_and_back(answer: OpenRunAnswer) -> None:
    assert answer_from_bytes(answer_to_bytes(answer)) == answer


@pytest.mark.parametrize("task", ["", "a" * (MAX_TEXT + 1), "a\x00b"])
def test_a_task_that_cannot_be_kept_is_refused(task: str) -> None:
    with pytest.raises(ValidationError):
        OpenRun(task=task)


@pytest.mark.parametrize(
    "message", [b"", b"{}", b'{"task": ""}', b'{"task": "a", "more": 1}']
)
def test_a_broken_request_is_refused(message: bytes) -> None:
    with pytest.raises(ContractError):
        request_from_bytes(message)


@pytest.mark.parametrize(
    "message", [b"", b"{}", b'{"outcome": "opened"}', b'{"outcome": "later"}']
)
def test_a_broken_answer_is_refused(message: bytes) -> None:
    with pytest.raises(ContractError):
        answer_from_bytes(message)
