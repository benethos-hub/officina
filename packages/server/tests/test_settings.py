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


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        ("https://Agents.example.org/", "https://agents.example.org"),
        ("https://agents.example.org:443", "https://agents.example.org"),
        ("https://agents.example.org:8443", "https://agents.example.org:8443"),
        ("http://localhost:8400", "http://localhost:8400"),
        ("http://127.0.0.1:80", "http://127.0.0.1"),
        ("http://[::1]:8400", "http://[::1]:8400"),
    ],
)
def test_the_public_address_is_kept_as_a_browser_names_it(
    secret: str, monkeypatch: pytest.MonkeyPatch, given: str, stored: str
) -> None:
    monkeypatch.setenv(f"{PREFIX}PUBLIC_ADDRESS", given)
    assert Settings().public_address == stored


@pytest.mark.parametrize(
    "variables",
    [
        # Passwords would travel in plain text.
        {"HOST": "0.0.0.0"},
        {"HOST": "192.0.2.7"},
        {"HOST": "192.0.2.7", "PUBLIC_ADDRESS": ""},
        {"PUBLIC_ADDRESS": "http://agents.example.org"},
        {"PUBLIC_ADDRESS": "http://192.0.2.7:8400"},
        {"PUBLIC_ADDRESS": "http://localhost.example.org"},
        # None of these is an address of a page.
        {"PUBLIC_ADDRESS": "agents.example.org"},
        {"PUBLIC_ADDRESS": "https://agents.example.org/page"},
        {"PUBLIC_ADDRESS": "https://ada@agents.example.org"},
        {"PUBLIC_ADDRESS": "https://agents.example.org\n"},
        {"PROXIES": "proxy.example"},
        {"PROXIES": "*"},
        # Everybody could say whose request it is.
        {"PROXIES": "0.0.0.0/0"},
        {"PROXIES": "192.0.2.7, ::/0"},
    ],
)
def test_a_server_that_lets_others_in_without_care_does_not_start(
    secret: str, monkeypatch: pytest.MonkeyPatch, variables: dict[str, str]
) -> None:
    for name, value in variables.items():
        monkeypatch.setenv(PREFIX + name, value)
    with pytest.raises(ValidationError) as refused:
        Settings()
    assert secret not in str(refused.value)


def test_an_empty_folder_of_the_pages_is_none(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The image names one. This is the way to its API alone."""
    monkeypatch.setenv(f"{PREFIX}PAGES_FOLDER", "")
    assert Settings().pages_folder is None


def test_an_empty_public_address_is_none(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{PREFIX}PUBLIC_ADDRESS", "")
    assert Settings().public_address is None


def test_a_server_behind_a_proxy_starts(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{PREFIX}HOST", "0.0.0.0")
    monkeypatch.setenv(f"{PREFIX}PUBLIC_ADDRESS", "https://agents.example.org")
    monkeypatch.setenv(f"{PREFIX}PROXIES", "192.0.2.7, 198.51.100.0/24")
    assert Settings().proxies == ("192.0.2.7", "198.51.100.0/24")


def test_several_hosts_stand_in_one_setting(
    secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Settings().remotes_without_tls == ()
    monkeypatch.setenv(f"{PREFIX}REMOTES_WITHOUT_TLS", "git.test:3000, 127.0.0.1:80,")
    assert Settings().remotes_without_tls == ("git.test:3000", "127.0.0.1:80")


def test_a_summary_of_a_chat_is_no_longer_than_the_record_takes(secret: str) -> None:
    assert Settings(summary_of_chat=6_000).summary_of_chat == 6_000
    with pytest.raises(ValidationError):
        Settings(summary_of_chat=6_001)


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


@pytest.mark.parametrize("kinds", ["note", "note, note", ""])
def test_a_note_alone_is_no_kind_to_mark(
    kinds: str, secret: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"{PREFIX}POINT_KINDS", kinds)
    with pytest.raises(ValidationError, match="point_kinds"):
        Settings()
    monkeypatch.setenv(f"{PREFIX}POINT_KINDS", "note, fact")
    assert Settings().point_kinds == ("note", "fact")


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
