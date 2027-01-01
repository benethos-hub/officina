"""An agent pauses when a gateway or a provider cannot serve it, and says why."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.exceptions import (
    ContentFilterError,
    ModelAPIError,
    ModelEmptyResponseError,
    ModelFeatureUnsupportedError,
    ModelHTTPError,
    ModelInvalidResponseError,
    ModelRequestTimeout,
    ModelSchemaTooComplexError,
    OutputTokenLimitExceeded,
)
from pydantic_ai.models import override_allow_model_requests

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.events import AgentFailed, AgentPaused, Event
from benethos_officina_common.messaging.turns import Briefing, Step, StepStored
from benethos_officina_worker.models import model_for
from benethos_officina_worker.shared.settings import Settings
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.agent import build_agent
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.repeating import Repeated
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.signs import Signs, Watched
from benethos_officina_worker.turns.trouble import pause_reason
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import reading_of
from given_messages import given

PREFIX = "OFFICINA_WORKER_"
MADE_UP = "made-up-value"
ENTRIES = {
    "anthropic": {
        "way": "gateway",
        "name": "small-model",
        "protocol": "anthropic",
        "model": "claude-haiku-5-5",
    },
    "openai": {"way": "gateway", "name": "small-model"},
}
PATHS = {"anthropic": "/v1/messages", "openai": "/chat/completions"}
READER = given(
    AgentType,
    name="reader",
    description="Reads files.",
    model="one",
    tools=("read_file",),
    spawns=(),
    instructions="Read what the task needs.",
)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "a.txt").write_text("words")
    return tmp_path


@pytest.fixture(params=["anthropic", "openai"])
def protocol(
    request: pytest.FixtureRequest, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> str:
    """Let the stand-in be the gateway for a model with this protocol."""
    protocol: str = request.param
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", "nats://nats.example")
    monkeypatch.setenv(f"{PREFIX}NATS_USER", "worker")
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", "unused")
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", MADE_UP)
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps({"one": ENTRIES[protocol]}))
    return protocol


async def _store(step: Step, takes: Messages, meets: UUID | None = None) -> StepStored:
    return given(StepStored, messages=())


async def _show(_: Any) -> None:
    return None


async def _last_event(folder: Path) -> Event:
    """Work through the turn of an agent and return its last event."""
    events: list[Event] = []

    async def report(event: Event) -> None:
        events.append(event)

    briefing = given(
        Briefing,
        turn=1,
        went_on=None,
        type=READER,
        task="Read a.txt.",
        project_id=None,
        instructions=None,
        record=None,
        thread_branch=None,
        lacks_repository=False,
        last_step=0,
        last_seq=0,
        confirm_within=30,
        max_requests=50,
        spawns=(),
        workflows=(),
        workflow=None,
        check=None,
        results=None,
        console=None,
        messages=(),
    )
    run_id, agent_id = uuid4(), uuid4()
    watched = Watched(
        model_for("one", Settings()), Signs(run_id, agent_id, 1, _show, 3)
    )
    no_tree: Any = None
    with override_allow_model_requests(True):
        await work_turn(
            lambda briefing: build_agent(briefing, Repeated(watched, 0)),
            briefing,
            Conversation([], _store),
            PlaceOfAgent(reading_of(folder), uuid4(), Tree(no_tree, uuid4(), 1)),
            Reporter(run_id, agent_id, 1, 0, report),
        )
    return events[-1]


def _refuse(provider: Any, status: int, error: dict[str, Any]) -> None:
    """Let the stand-in answer with an error that holds a key."""
    words = f"{error.get('message', 'No.')} The key was {MADE_UP}."
    provider.refused_with = status
    provider.refusals = [{"type": "error", "error": error | {"message": words}}]


@pytest.mark.usefixtures("protocol")
@pytest.mark.parametrize(
    ("status", "error", "reason"),
    [
        (500, {"type": "api_error"}, "provider_away"),
        (503, {"type": "api_error"}, "provider_away"),
        (529, {"type": "overloaded_error"}, "provider_away"),
        (429, {"type": "rate_limit_error"}, "provider_away"),
        (408, {"type": "timeout_error"}, "provider_away"),
        # LiteLLM has answered with both for its own limit.
        (400, {"type": "budget_exceeded", "code": "400"}, "money"),
        (429, {"type": "budget_exceeded", "code": "429"}, "money"),
        (402, {"type": "billing_error"}, "money"),
        (401, {"type": "authentication_error"}, "key"),
        (403, {"type": "permission_error"}, "key"),
        (404, {"type": "not_found_error"}, "model"),
        (
            400,
            {
                "type": "invalid_request_error",
                "message": "Invalid model name passed in model=small-model.",
            },
            "model",
        ),
        (403, {"type": "team_model_access_denied", "code": "403"}, "model"),
    ],
)
async def test_an_agent_pauses_with_the_reason_of_the_gateway(
    status: int,
    error: dict[str, Any],
    reason: str,
    provider: Any,
    folder: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _refuse(provider, status, error)
    paused = await _last_event(folder)
    assert isinstance(paused, AgentPaused)
    assert paused.data.reason == reason
    assert str(status) in paused.data.message.text
    assert MADE_UP not in paused.model_dump_json() + caplog.text


@pytest.mark.usefixtures("protocol")
async def test_a_model_that_a_key_may_not_use_is_no_refused_key(
    provider: Any, folder: Path
) -> None:
    """LiteLLM answers so when a name is not in the list of the models of a key."""
    message = (
        "The requested model 'small-model' is not available for this API key, or the"
        " model name is invalid. Check the models available to you and try again."
    )
    kind = {"type": "key_model_access_denied", "param": "model", "code": "403"}
    provider.refused_with = 403
    provider.refusals = [{"error": {"message": message, **kind}}]
    paused = await _last_event(folder)
    assert isinstance(paused, AgentPaused)
    assert paused.data.reason == "model"


@pytest.mark.usefixtures("protocol")
@pytest.mark.parametrize("status", [400, 413, 422])
async def test_an_agent_fails_when_its_own_request_is_refused(
    status: int, provider: Any, folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _refuse(provider, status, {"type": "invalid_request_error"})
    failed = await _last_event(folder)
    assert isinstance(failed, AgentFailed)
    assert str(status) in failed.data.message.text
    assert MADE_UP not in failed.model_dump_json() + caplog.text


async def test_an_agent_pauses_after_an_answer_that_breaks_the_protocol(
    protocol: str, provider: Any, folder: Path
) -> None:
    provider.answers[PATHS[protocol]] = "data: {not json\n\n"
    paused = await _last_event(folder)
    assert isinstance(paused, AgentPaused)
    assert paused.data.reason == "provider_away"


@pytest.mark.usefixtures("protocol")
async def test_an_agent_pauses_when_nobody_answers_at_the_address(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The port 1 is reserved, and nothing listens there.
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", "http://127.0.0.1:1")
    paused = await _last_event(folder)
    assert isinstance(paused, AgentPaused)
    assert paused.data.reason == "provider_away"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ModelEmptyResponseError("small", "nothing"), "provider_away"),
        (ModelInvalidResponseError("small", "wrong"), "provider_away"),
        (ModelRequestTimeout("small", 1.0), "provider_away"),
        (ModelAPIError("small", "no JSON"), "provider_away"),
        # A status that no kind stands for is not taken for an outage.
        (ModelHTTPError(418, "small"), None),
        (
            ModelHTTPError.for_category(
                ModelSchemaTooComplexError, status_code=400, model_name="small"
            ),
            None,
        ),
        (ModelFeatureUnsupportedError("small", "pictures", "none"), None),
        (ContentFilterError("refused"), None),
        (OutputTokenLimitExceeded("cut"), None),
        (ValueError("something else"), None),
    ],
)
def test_only_trouble_with_the_provider_is_a_reason(
    error: Exception, reason: str | None
) -> None:
    assert pause_reason(error) == reason
