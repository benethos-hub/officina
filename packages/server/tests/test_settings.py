"""The settings come from the environment and keep their secrets."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from benethos_officina_server.shared.settings import Settings

PREFIX = "OFFICINA_SERVER_"


@pytest.fixture
def secret(monkeypatch: pytest.MonkeyPatch) -> str:
    """Set the variables that have no default. The secrets hold this text."""
    secret = uuid4().hex
    url = f"postgresql://u:{secret}@db.example/x"  # pragma: allowlist secret
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", url)
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", "nats://nats.example")
    monkeypatch.setenv(f"{PREFIX}NATS_USER", "server")
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", secret)
    return secret


def test_the_defaults_stay_on_the_machine(secret: str) -> None:
    settings = Settings()
    assert settings.host == "127.0.0.1"
    assert settings.subject_prefix == "officina"
    assert settings.nats_password.get_secret_value() == secret


def test_several_hosts_stand_in_one_setting(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Settings().remotes_without_tls == ()
    monkeypatch.setenv(f"{PREFIX}REMOTES_WITHOUT_TLS", "git.test:3000, 127.0.0.1:80,")
    assert Settings().remotes_without_tls == ("git.test:3000", "127.0.0.1:80")


def test_a_question_is_a_kind_of_point_only_when_it_is_named(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Settings().point_kinds == (
        "decision",
        "fact",
        "convention",
        "warning",
        "finding",
    )
    monkeypatch.setenv(f"{PREFIX}POINT_KINDS", "fact, question")
    assert Settings().point_kinds == ("fact", "question")


def test_the_text_of_the_settings_holds_no_secret(secret: str) -> None:
    settings = Settings()
    for text in (str(settings), repr(settings), settings.model_dump_json()):
        assert secret not in text


@pytest.mark.parametrize(
    ("name", "value"),
    [("PORT", "0"), ("PORT", "many"), ("SUBJECT_PREFIX", "a.b"), ("NATS_USER", None)],
)
def test_a_refused_setting_does_not_show_the_others(
    name: str, value: str | None, secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if value is None:
        monkeypatch.delenv(f"{PREFIX}{name}")
    else:
        monkeypatch.setenv(f"{PREFIX}{name}", value)
    with pytest.raises(ValidationError) as failure:
        Settings()
    assert name.lower() in str(failure.value)
    assert secret not in str(failure.value)
