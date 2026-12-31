"""The example lists every variable, holds no secret and is read as meant."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from benethos_officina_server.shared.settings import Settings as ServerSettings
from benethos_officina_worker.shared.settings import Settings as WorkerSettings

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / ".env.example"


def _lines() -> list[str]:
    lines = EXAMPLE.read_text(encoding="utf-8").splitlines()
    return [line.removeprefix("# ") for line in lines if "OFFICINA_" in line]


def _variables(settings: type[BaseSettings]) -> set[str]:
    prefix = settings.model_config.get("env_prefix", "")
    return {f"{prefix}{field}".upper() for field in settings.model_fields}


def test_the_example_lists_every_variable_once() -> None:
    names = [line.split("=", 1)[0] for line in _lines()]
    assert len(names) == len(set(names))
    assert set(names) == _variables(ServerSettings) | _variables(WorkerSettings)


def test_the_example_holds_no_secret() -> None:
    values = dict(line.split("=", 1) for line in _lines())
    for name, value in values.items():
        if name.endswith(("_PASSWORD", "_KEY")):
            assert value == "", name


def test_the_example_has_an_entry_for_the_model_of_every_type() -> None:
    """Without one an agent of the type fails before it asks a model."""
    types = [one.read_text("utf-8") for one in ROOT.glob("config/agent-types/*.md")]
    lines = [line for text in types for line in text.splitlines()]
    named = {one.removeprefix("model: ") for one in lines if one.startswith("model: ")}
    values = dict(line.split("=", 1) for line in _lines())
    assert named == json.loads(values["OFFICINA_WORKER_MODELS"].strip("'")).keys()


@pytest.mark.parametrize("settings", [ServerSettings, WorkerSettings])
def test_the_example_is_valid_and_shows_the_defaults(
    settings: type[BaseSettings], monkeypatch: pytest.MonkeyPatch
) -> None:
    prefix = str(settings.model_config.get("env_prefix", ""))
    for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
        name, _, value = line.removeprefix("# ").partition("=")
        if not name.startswith(prefix):
            continue
        monkeypatch.setenv(name, value.strip("'"))
        if line.startswith("# "):
            default = settings.model_fields[name.removeprefix(prefix).lower()].default
            if isinstance(default, tuple):
                default = ",".join(default)
            assert value == ("" if default is None else str(default)), name
    settings()
