"""A text with the form of a secret is told, and an ordinary one is not.

Every secret here is made up while the test runs.
"""

from __future__ import annotations

import time

import pytest

from benethos_officina_common.forms_of_secrets import secret_in

MIXED = "Ab1" * 14
VALUE = MIXED[:9]
DIGITS = "A1B2" * 5
BASE32 = "ABCDEFGH" * 7


@pytest.mark.parametrize(
    ("text", "name"),
    [
        (f"sk-ant-{MIXED}", "a key of a model provider"),
        (f"glpat-{MIXED}", "a token of GitLab"),
        (f"glrt-{MIXED}", "a token of GitLab"),
        (f"gldt-{MIXED}", "a token of GitLab"),
        (f"ghp_{MIXED}", "a token of GitHub"),
        (f"github_pat_{MIXED}", "a token of GitHub"),
        (f"pypi-AgE{MIXED}", "a token of PyPI"),
        (f"ofct_{MIXED}", "a token of Officina"),
        (f"hf_{MIXED}", "a token of a registry"),
        (f"npm_{MIXED[:36]}", "a token of a registry"),
        (f"dckr_pat_{MIXED}", "a token of a registry"),
        (f"AKIA{DIGITS[:16]}", "a key of AWS"),
        (f"AIza{MIXED[:35]}", "a key of Google"),
        (f"ya29.{MIXED}", "a key of Google"),
        (f"abc1Q~{MIXED}", "a secret of Microsoft"),
        (f"AccountKey={MIXED}==", "a secret of Microsoft"),
        (f"SG.{MIXED[:22]}.{MIXED}", "a key of SendGrid"),
        (f"xoxb-{MIXED}", "a token of Slack"),
        (f"xapp-1-{MIXED}", "a token of Slack"),
        (f"sk_live_{MIXED}", "a key of Stripe"),
        (f"whsec_{MIXED}", "a key of Stripe"),
        (f"SU{BASE32}", "a seed of NATS"),
        ("-----BEGIN OPENSSH " + "PRIVATE KEY-----", "a private key"),
        (f"eyJ{MIXED}.{MIXED}.{MIXED}", "a JSON web token"),
        (f"otpauth://totp/a?secret={BASE32}", "a second factor"),
        (f"Authorization: Bearer {MIXED}", "a header that signs in"),
        (f"https://user:{MIXED}@git.example/one", "an address with a password"),
        (f"curl -u user:{MIXED} git.example", "a user with a password"),
        (f"The password is {MIXED[:9]}.", "a password or a key"),
        (f"API_KEY={MIXED}", "a password or a key"),
        (f"PASSWORD1={VALUE}", "a password or a key"),
        (f"TOKEN_V2={VALUE}", "a password or a key"),
        (f"SECRET_ACCESS='{VALUE}'", "a password or a key"),
        (f'"client_secret": "{MIXED}"', "a password or a key"),
        (f"The password of the test database is {VALUE}", "a password or a key"),
        (f"The password for ann is {VALUE}", "a password or a key"),
        (f"The Token of git.example.org Is `{VALUE}`.", "a password or a key"),
        (f"**Password:** {VALUE}", "a password or a key"),
        (f"| password | {VALUE} |", "a password or a key"),
        (f"psql --password {VALUE}", "a password or a key"),
        (f"Das Passwort lautet {VALUE}", "a password or a key"),
        (f"https://{MIXED}@git.example.org/a.git", "an address with a token"),
    ],
)
def test_the_form_of_a_secret_is_told(text: str, name: str) -> None:
    assert secret_in(f"The server says: {text}") == name


@pytest.mark.parametrize(
    "text",
    [
        "The fee is rounded up to a whole euro. See fees.py:12.",
        "The token is read from the file that TOKEN_FILE names.",
        "The password is asked for at the start and never stored.",
        "The setting password: /run/keys/one2three names a file.",
        "token = base64.b64encode(raw) is wrong. Use the bytes.",
        "Task-management-and-deployment is a word.",  # pragma: allowlist secret
        "Commit 3f2a9c1d5e7b8a6f4c2d1e0f9a8b7c6d5e4f3a2b broke the test.",
        "The remote is https://git.example/team/yard.git.",
        "The basic idea of version2 is one table for each kind.",
        "The password of the test database lies in the file settings.env",
        "The token is valid for 3600 seconds",
        "The password field is called login_password2",
        "The token of a user is kept in the table sessions2.",
        "The password has 12 characters. The test database is postgres16.",
        "The remote is https://user@git.example/team/yard2.git.",
        "primary_key: user_id_2",
        "foreign_key = users_2024",
        "sort_key: created_at_2",
        "cache_key: v2-packages-lock",
        "idempotency_key: order-2024-17",
        "The token endpoint is https://auth.example/v2/token",
        "TOKEN_V2_FILE=run_keys_v2",
    ],
)
def test_an_ordinary_text_is_none(text: str) -> None:
    assert secret_in(text) is None


@pytest.mark.parametrize(
    "part",
    ["password of ", "password is ", "token of the new test database of ann ", "a."],
)
def test_a_long_text_costs_little_time(part: str) -> None:
    """A note has up to 8,000 characters. The limit leaves room for a slow machine."""
    begun = time.process_time()
    assert secret_in(part * (8_000 // len(part))) is None
    assert time.process_time() - begun < 1
