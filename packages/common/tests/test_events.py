"""Every event survives the way to bytes and back, and nothing else does."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, get_args
from uuid import uuid4

import pytest
from pydantic import ValidationError

from benethos_officina_common.messages import ContractError
from benethos_officina_common.messaging.event_data import (
    MAX_CALLS_NAMED,
    MAX_KEEP,
    MAX_PAGES,
    MAX_QUERIES,
    AgentCompactedData,
    AgentFailedData,
    AgentFinishedData,
    AgentRemindedData,
    AgentStartedData,
    AgentWaitsData,
    AgentWentOnData,
    BranchLeftData,
    BranchPushedData,
    BranchStoredData,
    CommandCheckedData,
    CompactionFailedData,
    CompactionNotDoneData,
    CopyKeptData,
    FoundPage,
    MissingNeeds,
    ModelRequestedData,
    ModelRespondedData,
    PersonMessageData,
    SkillLoadEndedData,
    ThreadBranchData,
    ToolCalledData,
    ToolReturnedData,
    WaitingCall,
    WebSearchedData,
)
from benethos_officina_common.messaging.events import (
    AgentCompacted,
    AgentFailed,
    AgentFinished,
    AgentPaused,
    AgentReminded,
    AgentStarted,
    AgentWaits,
    AgentWentOn,
    BranchLeft,
    BranchPushed,
    BranchStored,
    CommandChecked,
    CompactionFailed,
    CompactionNotDone,
    CopyKept,
    Event,
    MessageNotTaken,
    MessageTaken,
    ModelRequested,
    ModelResponded,
    SkillLoadEnded,
    ToolCalled,
    ToolReturned,
    WebSearched,
    event_from_bytes,
    event_to_bytes,
)
from benethos_officina_common.messaging.pauses import AgentPausedData
from benethos_officina_common.texts import (
    MAX_ADDRESS,
    MAX_BRANCH,
    MAX_NAME,
    MAX_NAMES,
    MAX_TEXT,
    cut_text,
)
from given_messages import given

# As long as an address may be, of the character that takes the most room.
ADDRESS = "https://".ljust(MAX_ADDRESS, '"')
# As long as the name of a branch of the project may be.
BRANCH = "b" * MAX_BRANCH


def _frame() -> dict[str, Any]:
    return {
        "id": uuid4(),
        "run_id": uuid4(),
        "agent_id": uuid4(),
        "turn": 1,
        "seq": 1,
        "time": datetime.now(UTC),
    }


def _events(text: str = "text", name: str = "name", names: int = 1) -> list[Event]:
    """One event of each kind."""
    cut = cut_text(text)
    return [
        AgentStarted(
            **_frame(),
            data=given(AgentStartedData, agent=name, model=name, task=cut, record=cut),
        ),
        AgentWentOn(**_frame(), data=AgentWentOnData(reason="worker_lost")),
        ModelRequested(
            **_frame(), data=ModelRequestedData(request=1, purpose="points")
        ),
        ModelResponded(
            **_frame(),
            data=given(
                ModelRespondedData,
                text=cut,
                tools=(name,) * names,
                tools_cut=False,
                input_tokens=2,
                output_tokens=3,
                cache_read_tokens=1,
                cache_write_tokens=0,
                thinking_tokens=0,
            ),
        ),
        ToolCalled(
            **_frame(), data=ToolCalledData(call_id="call-1", tool=name, arguments=cut)
        ),
        ToolReturned(
            **_frame(),
            data=ToolReturnedData(
                call_id="call-1", tool=name, succeeded=True, result=cut
            ),
        ),
        CommandChecked(
            **_frame(),
            data=CommandCheckedData(
                call_id="call-1",
                stage="judge",
                verdict="unsure",
                reason=cut,
                input_tokens=2,
                output_tokens=3,
            ),
        ),
        WebSearched(
            **_frame(),
            data=WebSearchedData(
                call_id="call-1",
                question=cut,
                queries=(name,) * MAX_QUERIES,
                pages=(FoundPage(title=name, address=ADDRESS),) * MAX_PAGES,
                input_tokens=2,
                output_tokens=3,
            ),
        ),
        SkillLoadEnded(
            **_frame(),
            data=SkillLoadEndedData(
                call_id="call-1",
                skill="letter",
                loaded=True,
                missing=MissingNeeds(programs=("git",) * 50, python_packages=()),
            ),
        ),
        BranchStored(
            **_frame(),
            data=BranchStoredData(
                branch=BRANCH,
                commit="0a" * 20,
                origin=uuid4(),
                thread=ThreadBranchData(branch=BRANCH, outcome="beside"),
            ),
        ),
        BranchLeft(
            **_frame(),
            data=BranchLeftData(branch=BRANCH, commit="0a" * 20, origin=uuid4()),
        ),
        BranchPushed(
            **_frame(),
            data=BranchPushedData(call_id="call-1", branch=name, commit="0a" * 20),
        ),
        CopyKept(**_frame(), data=CopyKeptData(folder="a-folder")),
        MessageTaken(**_frame(), data=PersonMessageData(id=uuid4(), text=cut)),
        MessageNotTaken(**_frame(), data=PersonMessageData(id=uuid4(), text=cut)),
        AgentReminded(**_frame(), data=AgentRemindedData(text=cut)),
        AgentWaits(
            **_frame(),
            data=AgentWaitsData(
                calls=(WaitingCall(call_id="call-1", tool=name, waits_for="verdict"),)
            ),
        ),
        AgentPaused(
            **_frame(), data=AgentPausedData(reason="money", error=name, message=cut)
        ),
        AgentFinished(
            **_frame(),
            data=AgentFinishedData(
                result=cut, requests=1, input_tokens=2, output_tokens=3
            ),
        ),
        AgentCompacted(
            **_frame(),
            data=AgentCompactedData(
                context_tokens=9,
                asked_by="person",
                keep=text[:MAX_KEEP],
                summary=cut,
                messages=(uuid4(),) * names,
                answers=(name,) * min(names, MAX_CALLS_NAMED),
                points=(1,) * names,
                skills=("one-skill",) * names,
                left_out=(name,) * min(names, MAX_CALLS_NAMED),
                requests=2,
                input_tokens=20,
                cache_read_tokens=18,
                output_tokens=3,
            ),
        ),
        CompactionFailed(
            **_frame(),
            data=CompactionFailedData(reason=cut, asked_by="limit", next_at=99),
        ),
        CompactionNotDone(**_frame(), data=CompactionNotDoneData(keep=None)),
        AgentFailed(**_frame(), data=AgentFailedData(error=name, message=cut)),
    ]


def test_the_events_above_are_all_that_there_are() -> None:
    of_the_contract, _ = get_args(Event)
    assert {type(event) for event in _events()} == set(get_args(of_the_contract))


def _event(kind: str) -> Event:
    (event,) = [event for event in _events() if event.kind == kind]
    return event


def _changed(**fields: Any) -> bytes:
    message = json.loads(event_to_bytes(_event("model_requested")))
    return json.dumps(message | fields).encode()


@pytest.mark.parametrize("event", _events(), ids=lambda event: event.kind)
def test_an_event_survives_the_way_to_bytes_and_back(event: Event) -> None:
    assert event_from_bytes(event_to_bytes(event)) == event


def test_the_message_the_refusals_start_from_is_valid() -> None:
    assert event_from_bytes(_changed()).kind == "model_requested"


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "agent_slept"},
        {"mood": "good"},
        {"data": {"request": 1, "purpose": None, "mood": "good"}},
        {"data": {"request": 1}},
        {"contract": 3},
        {"turn": 0},
        {"turn": None},
        {"seq": 0},
        {"seq": 2**53},
        {"time": "2026-01-02T03:04:05"},
        {"time": "0001-01-01T00:00:00+14:00"},
    ],
    ids=str,
)
def test_a_message_that_breaks_the_contract_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ContractError):
        event_from_bytes(_changed(**fields))


@pytest.mark.parametrize("kind", ["tool_called", "tool_returned"])
def test_a_tool_event_needs_the_id_of_the_call(kind: str) -> None:
    message = json.loads(event_to_bytes(_event(kind)))
    assert message["data"]["call_id"] == "call-1"
    for call_id in ("", "a" * 201, " a", "a\n", None):
        message["data"]["call_id"] = call_id
        with pytest.raises(ContractError):
            event_from_bytes(json.dumps(message).encode())
    del message["data"]["call_id"]
    with pytest.raises(ContractError):
        event_from_bytes(json.dumps(message).encode())


@pytest.mark.parametrize(
    "field", ["cache_read_tokens", "cache_write_tokens", "thinking_tokens"]
)
def test_an_answer_says_the_number_of_each_kind_of_token(field: str) -> None:
    message = json.loads(event_to_bytes(_event("model_responded")))
    assert event_from_bytes(json.dumps(message).encode()).kind == "model_responded"
    message["data"][field] = None
    with pytest.raises(ContractError):
        event_from_bytes(json.dumps(message).encode())
    del message["data"][field]
    with pytest.raises(ContractError):
        event_from_bytes(json.dumps(message).encode())


@pytest.mark.parametrize("commit", ["", "HEAD", "0a" * 19, "0A" * 20, "0a" * 20 + "\n"])
def test_a_commit_is_named_by_its_whole_number(commit: str) -> None:
    with pytest.raises(ValidationError):
        BranchStoredData(branch="work", commit=commit, origin=None, thread=None)


@pytest.mark.parametrize("branch", ["a b", "-a", "a..b", "a/", ""])
def test_a_branch_of_the_project_has_a_name_that_a_task_can_give(branch: str) -> None:
    commit = "0a" * 20
    ThreadBranchData(branch="officina/parking_1/count-cars_2", outcome="moved")
    with pytest.raises(ValidationError):
        ThreadBranchData(branch=branch, outcome="moved")
    with pytest.raises(ValidationError):
        BranchStoredData(branch=branch, commit=commit, origin=None, thread=None)
    with pytest.raises(ValidationError):
        BranchLeftData(branch=branch, commit=commit, origin=None)


@pytest.mark.parametrize("message", [b"", b"{", b"\xff", b"[]"])
def test_bytes_that_are_no_event_are_refused(message: bytes) -> None:
    with pytest.raises(ContractError):
        event_from_bytes(message)


@pytest.mark.parametrize(
    "address",
    [
        "ftp://pages.example",
        "https://",
        "https://pages.example/a b",
        "https://pages.example/\u202e",
        "javascript:alert(1)",
        ADDRESS + "a",
    ],
)
def test_a_page_has_an_address_of_the_web(address: str) -> None:
    with pytest.raises(ValidationError):
        FoundPage(title="A page", address=address)


def test_a_refusal_holds_no_content() -> None:
    with pytest.raises(ContractError) as refusal:
        event_from_bytes(_changed(mood="private words"))
    assert "private" not in str(refusal.value)


def test_a_time_is_turned_into_utc() -> None:
    zone = timezone(timedelta(hours=2))
    frame = _frame()
    frame["time"] = datetime(2026, 1, 2, 3, 4, 5, tzinfo=zone)
    event = ModelRequested(**frame, data=given(ModelRequestedData, request=1))
    assert event.time.isoformat() == "2026-01-02T01:04:05+00:00"


def test_an_event_cannot_be_changed() -> None:
    event = _events()[0]
    with pytest.raises(ValidationError):
        event.seq = 2  # type: ignore[misc]


@pytest.mark.parametrize("character", ["\x01", "\U0001f600", '"'])
def test_the_largest_event_stays_far_below_the_limit_of_nats(character: str) -> None:
    events = _events(character * MAX_TEXT, character * MAX_NAME, MAX_NAMES)
    assert max(len(event_to_bytes(event)) for event in events) < 256 * 1024
