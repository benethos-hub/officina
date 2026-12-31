"""A logical name leads to a model, through the gateway or directly."""

from __future__ import annotations

import json
from base64 import b64encode
from dataclasses import replace
from typing import Any, get_args
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from pydantic_ai import Agent
from pydantic_ai.direct import model_request
from pydantic_ai.messages import (
    BinaryImage,
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models import Model, override_allow_model_requests
from pydantic_ai.models.anthropic import (
    AnthropicModel,
    AnthropicStaleThinkingBlockWarning,
)
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel

from benethos_officina_common.descriptions.agent_types import Effort
from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_worker.models import (
    ModelNameError,
    compact_at,
    effort_for,
    marked,
    model_for,
    protocol_of,
    searcher_for,
    sees,
    settings_for,
)
from benethos_officina_worker.shared.caller import CALLER
from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.shared.settings import Settings
from benethos_officina_worker.turns.signs import Signs, Watched
from benethos_officina_worker.web.search import search

PREFIX = "OFFICINA_WORKER_"
QUESTION: list[ModelMessage] = [ModelRequest.user_text_prompt("Hello.")]
MODELS = {
    "small": {"way": "gateway", "name": "small-model"},
    "large": {"way": "direct", "name": "anthropic:large-model", "key": "a-key"},
    "wrong": {"way": "direct", "name": "nobody:model", "key": "a-key"},
}
# An entry of the gateway for a Claude model.
CLAUDE = {
    "way": "gateway",
    "name": "small-model",
    "protocol": "anthropic",
    "model": "claude-haiku-5-5",
}
# What the libraries of the providers read from the environment by themselves.
SURROUNDINGS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_CUSTOM_HEADERS",
    "OPENAI_API_KEY",
    "OPENAI_ADMIN_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_CUSTOM_HEADERS",
    "OPENAI_ORG_ID",
    "OPENAI_PROJECT_ID",
)


@pytest.fixture
def secret(monkeypatch: pytest.MonkeyPatch) -> str:
    """Set the variables of a worker. Each secret holds this text."""
    secret = uuid4().hex
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", "nats://nats.example")
    monkeypatch.setenv(f"{PREFIX}NATS_USER", "worker")
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", secret)
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", "http://gateway.example:4000")
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", secret)
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps(MODELS))
    return secret


@pytest.fixture
def surroundings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fill the variables with values that a request would show."""
    for name in SURROUNDINGS:
        value = "marked"
        if name.endswith("_HEADERS"):
            value = "x-marked: marked\nAuthorization: marked\nx-api-key: marked"
        elif name.endswith("_URL"):
            value = "http://marked.example"
        monkeypatch.setenv(name, value)


def _settings(monkeypatch: pytest.MonkeyPatch, **entry: Any) -> Settings:
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps({"one": entry}))
    return Settings()


def test_a_gateway_entry_points_at_the_address_of_the_settings(secret: str) -> None:
    model = model_for("small", Settings())
    assert isinstance(model, WrapperModel)
    assert isinstance(model.wrapped, OpenAIChatModel)
    assert model.model_name == "small-model"
    assert model.system == "litellm"
    assert (model.base_url or "").startswith("http://gateway.example:4000")


def test_a_direct_entry_leads_to_the_named_provider(secret: str) -> None:
    model = model_for("large", Settings())
    assert isinstance(model, AnthropicModel)
    assert model.model_name == "large-model"


def test_an_unknown_name_lists_the_known_ones(secret: str) -> None:
    with pytest.raises(ModelNameError, match="Known names: large, small, wrong."):
        model_for("huge", Settings())


def test_an_unknown_provider_is_refused(secret: str) -> None:
    with pytest.raises(ModelNameError, match="The model wrong cannot be used"):
        model_for("wrong", Settings())


@pytest.mark.parametrize("name", ["GATEWAY_ADDRESS", "GATEWAY_KEY"])
def test_the_gateway_is_needed_for_its_models_only(
    name: str, secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(PREFIX + name)
    model_for("large", Settings())
    with pytest.raises(ModelNameError, match=PREFIX + name):
        model_for("small", Settings())


@pytest.mark.usefixtures("secret", "surroundings")
@pytest.mark.parametrize(
    ("entry", "path"),
    [
        ({"way": "gateway", "name": "m"}, "/chat/completions"),
        (CLAUDE, "/v1/messages"),
        ({"way": "direct", "name": "openai-chat:m"}, "/chat/completions"),
        ({"way": "direct", "name": "openai:m"}, "/responses"),
        ({"way": "direct", "name": "anthropic:m"}, "/v1/messages"),
    ],
)
async def test_nothing_of_the_surroundings_shows_in_a_request(
    entry: dict[str, str], path: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = uuid4().hex
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", key)
    own = {} if entry["way"] == "gateway" else {"key": key, "address": provider.address}
    model = model_for("one", _settings(monkeypatch, **entry, **own))
    with override_allow_model_requests(True):
        result = await Agent(model).run("Hello.")
    assert result.output == "Done."
    [(asked, headers, body)] = provider.requests
    assert asked.partition("?")[0] == path
    assert key in (headers.get("x-api-key"), headers.get("authorization", "")[7:])
    sent = json.dumps([asked, headers, body])
    assert "marked" not in sent
    assert not {"openai-organization", "openai-project"} & headers.keys()


@pytest.mark.usefixtures("secret", "surroundings")
async def test_nothing_of_the_surroundings_shows_in_a_search(
    provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = uuid4().hex
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", f"{provider.address}/v1")
    monkeypatch.setenv(f"{PREFIX}GATEWAY_KEY", key)
    monkeypatch.setenv(f"{PREFIX}SEARCH_MODEL", "one")
    searcher = searcher_for(_settings(monkeypatch, **CLAUDE))
    assert searcher is not None
    with override_allow_model_requests(True):
        await search(searcher, "Which one?")
    [request] = provider.requests
    assert key in (request[1].get("x-api-key"), request[1]["authorization"][7:])
    assert "marked" not in json.dumps(request)


MARKS = Marks(run=uuid4(), agent=uuid4(), project=uuid4())
IDS = {"run": MARKS.run, "agent": MARKS.agent, "project": MARKS.project}


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize("way", ["agent", "claude", "search"])
@pytest.mark.parametrize("project", [MARKS.project, None])
async def test_a_request_through_the_gateway_carries_the_ids(
    way: str, project: UUID | None, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)
    monkeypatch.setenv(f"{PREFIX}SEARCH_MODEL", "one")
    entry = CLAUDE if way != "agent" else {"way": "gateway", "name": "m"}
    settings = _settings(monkeypatch, **entry)
    model = searcher_for(settings) if way == "search" else model_for("one", settings)
    assert model is not None
    marks = replace(MARKS, project=project)
    with override_allow_model_requests(True):
        # The second one is for another agent and carries its own id.
        await model_request(marked(model, marks), QUESTION)
        await model_request(marked(model, replace(marks, agent=marks.run)), QUESTION)
    known = {name: str(one) for name, one in IDS.items() if one is not None}
    if project is None:
        del known["project"]
    carried = [
        json.loads(headers["x-litellm-spend-logs-metadata"])
        for _, headers, _ in provider.requests
    ]
    assert carried == [known, known | {"agent": str(MARKS.run)}]
    for _, headers, body in provider.requests:
        assert headers["user-agent"] == CALLER
        # The ids stand in that one header. LiteLLM hands on to the provider what the
        # body says about a user.
        del headers["x-litellm-spend-logs-metadata"]
        assert not [one for one in known.values() if one in json.dumps([headers, body])]
        assert not {"metadata", "user", "safety_identifier"} & body.keys()


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize("name", ["openai-chat:m", "anthropic:m"])
async def test_a_request_to_a_provider_carries_no_id(
    name: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = {"way": "direct", "name": name, "key": "k", "address": provider.address}
    model = marked(model_for("one", _settings(monkeypatch, **entry)), MARKS)
    with override_allow_model_requests(True):
        await model_request(model, QUESTION)
    [request] = provider.requests
    assert CALLER not in json.dumps(request)
    assert not [one for one in IDS.values() if str(one) in json.dumps(request)]


@pytest.mark.usefixtures("secret", "surroundings")
@pytest.mark.parametrize(
    ("name", "address"),
    [
        ("anthropic:m", "https://api.anthropic.com"),
        ("openai:m", "https://api.openai.com/v1"),
        ("openai-chat:m", "https://api.openai.com/v1"),
    ],
)
def test_a_direct_entry_without_an_address_leads_to_the_provider(
    name: str, address: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(monkeypatch, way="direct", name=name, key="a-key")
    assert (model_for("one", settings).base_url or "").rstrip("/") == address


@pytest.mark.usefixtures("secret", "surroundings")
async def test_a_server_of_ones_own_can_do_without_a_key(
    provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(
        monkeypatch,
        way="direct",
        name="openai-chat:m",
        address=provider.address,
        needs_key=False,
    )
    with override_allow_model_requests(True):
        await Agent(model_for("one", settings)).run("Hello.")
    [(_, headers, _)] = provider.requests
    assert headers["authorization"] == "Bearer no-key"


@pytest.mark.usefixtures("secret", "surroundings")
@pytest.mark.parametrize(
    ("entry", "reason"),
    [
        ({"way": "direct", "name": "anthropic:m"}, "has no key"),
        ({"way": "direct", "name": "openai:m", "key": ""}, "has no key"),
        ({"way": "direct", "name": "m", "key": "k"}, "the form provider:model"),
        ({"way": "direct", "name": "groq:m", "key": "k"}, "Known providers"),
        (
            {"way": "direct", "name": "openai:m", "needs_key": False},
            "an address of its own",
        ),
        (
            {
                "way": "direct",
                "name": "anthropic:m",
                "address": "http://a.example",
                "needs_key": False,
            },
            "the protocol of OpenAI",
        ),
        ({"way": "gateway", "name": "m", "key": "k"}, "Only the way direct"),
        ({"way": "gateway", "name": "m", "address": "http://a.example"}, "Only the"),
        ({"way": "gateway", "name": "m", "protocol": "anthropic"}, "the real name"),
        ({"way": "gateway", "name": "m", "cache": "1h"}, "protocol of Anthropic"),
        ({"way": "gateway", "name": "m", "model": "n"}, "protocol of Anthropic"),
        (
            {"way": "direct", "name": "openai:m", "key": "k", "cache": "5m"},
            "Only the provider anthropic",
        ),
        (
            {"way": "direct", "name": "anthropic:m", "key": "k", "model": "n"},
            "Only the way gateway",
        ),
        (
            {"way": "direct", "name": "m", "key": "k", "protocol": "anthropic"},
            "Only the way gateway",
        ),
    ],
)
def test_an_entry_that_does_not_fit_is_refused_with_a_reason(
    entry: dict[str, Any], reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(monkeypatch, **entry)
    with pytest.raises(ModelNameError, match=reason):
        model_for("one", settings)


@pytest.fixture
def through_gateway(
    secret: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Let the stand-in be the gateway."""
    monkeypatch.setenv(f"{PREFIX}GATEWAY_ADDRESS", provider.address)


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize("directly", [False, True])
@pytest.mark.parametrize(
    ("cache", "kept"), [({}, "5m"), ({"cache": "5m"}, "5m"), ({"cache": "1h"}, "1h")]
)
async def test_a_claude_model_keeps_the_prompt_in_the_cache(
    cache: dict[str, str],
    kept: str,
    directly: bool,
    provider: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    direct = {"way": "direct", "name": "anthropic:claude-haiku-5-5", "key": "k"}
    entry = direct | {"address": provider.address} if directly else CLAUDE
    model = model_for("one", _settings(monkeypatch, **entry, **cache))
    with override_allow_model_requests(True):
        await Agent(marked(model, MARKS), instructions="Be short.").run("Hello.")
    [(_, _, body)] = provider.requests
    assert body["cache_control"] == {"type": "ephemeral", "ttl": kept}


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize(
    "real", ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]
)
async def test_the_real_name_sets_the_longest_answer(
    real: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = model_for("one", _settings(monkeypatch, **CLAUDE | {"model": real}))
    with override_allow_model_requests(True):
        await model_request(model, QUESTION)
    [(_, _, body)] = provider.requests
    # The gateway knows the model under its own name.
    assert body["model"] == "small-model"
    assert body["max_tokens"] == 128_000


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize("effort", get_args(Effort))
@pytest.mark.parametrize(
    "real", ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]
)
async def test_an_effort_adds_itself_to_a_request_and_nothing_else(
    real: str, effort: Effort, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = model_for("one", _settings(monkeypatch, **CLAUDE | {"model": real}))
    watched = _watched(marked(model, MARKS))
    assert effort_for(watched, effort) == effort
    settings = settings_for(watched, effort)
    with override_allow_model_requests(True):
        await model_request(model, QUESTION)
        await model_request(model, QUESTION, model_settings=settings)
    [(_, _, without), (_, _, body)] = provider.requests
    assert "thinking" not in without
    assert body == without | {"output_config": {"effort": effort}}


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize(
    ("entry", "effort", "protocol"),
    [
        ({"way": "gateway", "name": "m"}, "low", "OpenAI"),
        ({"way": "direct", "name": "openai:m", "key": "k"}, "low", "OpenAI"),
        # The provider refuses an effort for the first and this one for the second.
        (CLAUDE | {"model": "claude-haiku-4-5"}, "low", "Anthropic"),
        (CLAUDE | {"model": "claude-sonnet-4-6"}, "xhigh", "Anthropic"),
    ],
)
def test_a_model_that_takes_no_effort_gets_none(
    entry: dict[str, Any],
    effort: Effort,
    protocol: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = marked(model_for("one", _settings(monkeypatch, **entry)), MARKS)
    assert effort_for(model, effort) is None
    assert protocol_of(model) == protocol


QWEN = {"way": "gateway", "name": "m", "efforts": ["low", "high"], "effort": "low"}


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize(
    ("entry", "asked", "sent"),
    [
        (QWEN, None, "low"),
        (QWEN, "high", "high"),
        # The model lacks it. The level of the entry comes in its place.
        (QWEN, "max", "low"),
        (QWEN | {"effort": None}, None, None),
        (QWEN | {"effort": None}, "high", "high"),
        (QWEN | {"effort": None}, "max", None),
        (CLAUDE | {"effort": "low"}, None, "low"),
        (CLAUDE | {"effort": "low"}, "max", "max"),
        # The entry can name fewer levels than the framework knows.
        (CLAUDE | {"efforts": ["low", "high"], "effort": "low"}, "max", "low"),
    ],
)
async def test_an_entry_names_the_efforts_of_a_model(
    entry: dict[str, Any],
    asked: Effort | None,
    sent: Effort | None,
    provider: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = marked(model_for("one", _settings(monkeypatch, **entry)), MARKS)
    effort = effort_for(model, asked)
    assert effort == sent
    of_type = None if asked is None or effort is None else settings_for(model, effort)
    with override_allow_model_requests(True):
        await Agent(model, model_settings=of_type).run("Go on.")
    [(_, _, body)] = provider.requests
    if entry["name"] == "m":
        assert body.get("reasoning_effort") == sent
        assert "output_config" not in body
    else:
        assert body.get("output_config") == (sent and {"effort": sent})


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize(
    ("entry", "field"),
    [
        (QWEN, "max_completion_tokens"),
        (CLAUDE, "max_tokens"),
        (
            {"way": "direct", "name": "openai-chat:m", "key": "k"},
            "max_completion_tokens",
        ),
        ({"way": "direct", "name": "openai:m", "key": "k"}, "max_output_tokens"),
        ({"way": "direct", "name": "anthropic:m", "key": "k"}, "max_tokens"),
    ],
)
async def test_an_entry_names_the_largest_output(
    entry: dict[str, Any], field: str, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    if entry["way"] == "direct":
        entry = entry | {"address": provider.address}
    for limit in (None, 4_000):
        settings = _settings(monkeypatch, **entry | {"max_output": limit})
        with override_allow_model_requests(True):
            await Agent(model_for("one", settings)).run("Go on.")
    [(_, _, without), (_, _, body)] = provider.requests
    # The framework asks for a stream by itself when an answer can be very long.
    for one in (without, body):
        one.pop("stream", None)
    assert body == without | {field: 4_000}


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize(
    "entry",
    [
        {"way": "gateway", "name": "m", "effort": "high"},
        QWEN | {"effort": "max"},
        CLAUDE | {"model": "claude-haiku-4-5", "effort": "low"},
        CLAUDE | {"efforts": ["low"], "effort": "high"},
    ],
)
def test_an_effort_of_an_entry_that_its_model_lacks_is_refused(
    entry: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ModelNameError, match="does not take it"):
        model_for("one", _settings(monkeypatch, **entry))


async def _show_nothing(sign: RequestSign) -> None:
    pass


def _watched(model: Model) -> Model:
    return Watched(model, Signs(uuid4(), uuid4(), 1, _show_nothing, 3))


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize("watched", [True, False])
async def test_an_agent_goes_on_when_its_instructions_have_changed(
    watched: bool, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    thinking = {"type": "thinking", "thinking": "", "signature": "a-signature"}
    answer = provider.answers["/v1/messages"]
    answer["content"] = [thinking, {"type": "text", "text": "Done."}]
    model = marked(model_for("one", _settings(monkeypatch, **CLAUDE)), MARKS)
    if watched:
        model = _watched(model)
    refusal = "messages.1: The block is bound to a different conversation."
    error = {"type": "invalid_request_error", "message": refusal}
    with override_allow_model_requests(True):
        first = await Agent(model, instructions="Be short.").run("Hello.")
        # The steps of an agent are stored as JSON between its turns.
        stored = ModelMessagesTypeAdapter.validate_json(first.all_messages_json())
        provider.refusals.append({"type": "error", "error": error})
        with pytest.warns(AnthropicStaleThinkingBlockWarning):
            result = await Agent(model, instructions="Be long.").run(
                "Go on.", message_history=stored
            )
    assert result.output == "Done."
    _, refused, taken = provider.requests
    for _, headers, body in (refused, taken):
        assert body["messages"][1]["content"][0] == thinking
        assert str(MARKS.run) in headers["x-litellm-spend-logs-metadata"]
    binding = taken[2]["thinking"]["block_binding"]
    assert binding == {"prefix_mismatch_behavior": "drop_block"}


def _stream(*events: dict[str, Any], named: bool = True) -> str:
    lines = [
        f"event: {one['type']}\n" * named + f"data: {json.dumps(one)}\n\n"
        for one in events
    ]
    return "".join(lines)


@pytest.mark.usefixtures("through_gateway")
async def test_the_estimate_of_the_provider_counts_thinking_that_it_keeps_back(
    provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    usage = {"input_tokens": 9, "output_tokens": 700}
    begun = provider.answers["/v1/messages"] | {"content": [], "stop_reason": None}
    empty = {"type": "thinking", "thinking": "", "signature": ""}

    def delta(**fields: Any) -> dict[str, Any]:
        return {"type": "content_block_delta", "index": 0, "delta": fields}

    provider.answers["/v1/messages"] = _stream(
        {"type": "message_start", "message": begun},
        {"type": "content_block_start", "index": 0, "content_block": empty},
        delta(type="thinking_delta", thinking="", estimated_tokens=250),
        delta(type="thinking_delta", thinking="", estimated_tokens=None),
        delta(type="thinking_delta", thinking="", estimated_tokens=400),
        delta(type="signature_delta", signature="a-signature"),
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": "end_turn", "stop_sequence": None},
            "usage": usage,
        },
        {"type": "message_stop"},
    )
    shown: list[RequestSign] = []

    async def show(sign: RequestSign) -> None:
        shown.append(sign)

    model = marked(model_for("one", _settings(monkeypatch, **CLAUDE)), MARKS)
    watched = Watched(model, Signs(uuid4(), uuid4(), 1, show, 3))
    with override_allow_model_requests(True):
        answer = await model_request(watched, QUESTION)
    assert (shown[-1].phase, shown[-1].tokens) == (None, 650)
    # What was used stays what the provider says at the end.
    assert (answer.usage.input_tokens, answer.usage.output_tokens) == (9, 700)
    assert answer.parts == [
        ThinkingPart("", signature="a-signature", provider_name="anthropic")
    ]
    [(_, headers, _)] = provider.requests
    assert "thinking-token-count-2026-05-13" in headers["anthropic-beta"]
    assert str(MARKS.run) in headers["x-litellm-spend-logs-metadata"]


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize("streams", [True, False])
async def test_a_model_with_the_other_protocol_answers_in_parts_or_whole(
    streams: bool, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def chunk(*choices: dict[str, Any], **more: Any) -> dict[str, Any]:
        known = {"id": "1", "object": "chat.completion.chunk", "created": 1}
        return known | {"type": "", "model": "m", "choices": choices} | more

    if streams:
        said = {"index": 0, "delta": {"role": "assistant", "content": "Done."}}
        ended = {"index": 0, "delta": {}, "finish_reason": "stop"}
        usage = {"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10}
        parts = (chunk(said), chunk(ended), chunk(usage=usage))
        provider.answers["/chat/completions"] = (
            _stream(*parts, named=False) + "data: [DONE]\n\n"
        )
    entry = {"way": "gateway", "name": "m", "streams": streams}
    model = marked(model_for("one", _settings(monkeypatch, **entry)), MARKS)
    with override_allow_model_requests(True):
        answer = await model_request(_watched(model), QUESTION)
    assert answer.text == "Done."
    if streams:
        assert (answer.usage.input_tokens, answer.usage.output_tokens) == (8, 2)
    [(_, headers, body)] = provider.requests
    assert body.get("stream", False) == streams
    assert headers["user-agent"] == CALLER
    assert str(MARKS.run) in headers["x-litellm-spend-logs-metadata"]


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize(
    ("entry", "window"),
    [
        (CLAUDE, 1_000_000),
        (CLAUDE | {"context_window": 200_000}, 200_000),
        ({"way": "gateway", "name": "nobody-knows-it"}, None),
        (
            {"way": "gateway", "name": "nobody-knows-it", "context_window": 32_000},
            32_000,
        ),
        (MODELS["large"] | {"context_window": 64_000}, 64_000),
    ],
)
def test_the_size_of_a_context_is_known_or_named_and_not_guessed(
    entry: dict[str, Any], window: int | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = marked(model_for("one", _settings(monkeypatch, **entry)), MARKS)
    assert _watched(model).context_window == window


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize(
    ("entry", "size"),
    [
        (CLAUDE, 80_000),
        (CLAUDE | {"model": "claude-opus-5-6"}, 150_000),
        ({"way": "direct", "name": "anthropic:claude-haiku-5-5", "key": "k"}, 80_000),
        (CLAUDE | {"compact_at": 20_000}, 20_000),
        (CLAUDE | {"compact_at": "25%"}, 250_000),
        ({"way": "gateway", "name": "nobody-knows-it"}, 150_000),
        # A number of its own is taken as it is, and any other stays below the window.
        ({"way": "gateway", "name": "m", "context_window": 32_000}, 22_400),
        (
            {"way": "gateway", "name": "m", "context_window": 32_000}
            | {"compact_at": 30_000},
            30_000,
        ),
        (
            {"way": "gateway", "name": "m", "context_window": 32_000}
            | {"compact_at": "50%"},
            16_000,
        ),
    ],
)
def test_a_history_is_compacted_at_a_size_that_fits_the_model(
    entry: dict[str, Any], size: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = marked(model_for("one", _settings(monkeypatch, **entry)), MARKS)
    assert compact_at(_watched(model)) == size


@pytest.mark.usefixtures("secret")
def test_a_share_needs_a_window_that_is_known(monkeypatch: pytest.MonkeyPatch) -> None:
    entry = {"way": "gateway", "name": "nobody-knows-it", "compact_at": "60%"}
    with pytest.raises(ModelNameError, match="context_window"):
        model_for("one", _settings(monkeypatch, **entry))


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize("size", [0, 4_999, "5%", "100%", "60", "0%"])
def test_a_size_that_makes_no_sense_is_refused(
    size: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValidationError):
        _settings(monkeypatch, way="gateway", name="m", compact_at=size)


@pytest.mark.usefixtures("secret")
@pytest.mark.parametrize(
    ("entry", "seen"),
    [
        (CLAUDE, True),
        ({"way": "direct", "name": "anthropic:m", "key": "k"}, True),
        (CLAUDE | {"sees": False}, False),
        ({"way": "gateway", "name": "m"}, False),
        ({"way": "direct", "name": "openai:m", "key": "k"}, False),
        ({"way": "gateway", "name": "m", "sees": True}, True),
    ],
)
def test_a_claude_model_sees_and_another_one_when_its_entry_says_so(
    entry: dict[str, Any], seen: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = model_for("one", _settings(monkeypatch, **entry))
    assert sees(_watched(marked(model, MARKS))) == seen


@pytest.mark.usefixtures("through_gateway")
@pytest.mark.parametrize(
    "entry", [CLAUDE, {"way": "gateway", "name": "m", "sees": True}]
)
async def test_a_picture_goes_to_a_model_with_the_text_on_it(
    entry: dict[str, Any], provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = {"file": "sign.png", "version": 1}
    picture = BinaryImage(b"points", media_type="image/png", vendor_metadata=file)
    result = ToolReturnPart("look", ["A text.", picture], tool_call_id="1")
    talk = [
        *QUESTION,
        ModelResponse([ToolCallPart("look", {}, tool_call_id="1")]),
        ModelRequest([result]),
    ]
    model = model_for("one", _settings(monkeypatch, **entry))
    with override_allow_model_requests(True):
        await model_request(model, talk)
    [(_, _, body)] = provider.requests
    sent = json.dumps(body["messages"])
    assert "A text." in sent
    assert b64encode(b"points").decode() in sent
    assert "sign.png" not in sent


@pytest.mark.parametrize("name", ["anthropic:m", "nobody:m", "openai:m"])
def test_the_key_of_an_entry_shows_nowhere(
    name: str, secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(monkeypatch, way="direct", name=name, key=secret)
    texts = [str(settings), repr(settings), settings.model_dump_json()]
    try:
        texts.append(repr(model_for("one", settings)))
    except ModelNameError as error:
        texts.append(str(error))
    monkeypatch.setenv(
        f"{PREFIX}MODELS",
        json.dumps({"one": {"way": "direct", "key": secret, "other": secret}}),
    )
    with pytest.raises(ValidationError) as failure:
        Settings()
    assert all(secret not in text for text in [*texts, str(failure.value)])


def test_the_text_of_the_settings_holds_no_secret(secret: str) -> None:
    settings = Settings()
    for text in (str(settings), repr(settings), settings.model_dump_json()):
        assert secret not in text


def test_a_refused_mapping_does_not_show_the_other_settings(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{PREFIX}MODELS", '{"small": {"way": "elsewhere"}}')
    with pytest.raises(ValidationError) as failure:
        Settings()
    assert secret not in str(failure.value)
