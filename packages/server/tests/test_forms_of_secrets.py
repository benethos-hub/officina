"""A text with the form of a secret is told, and an ordinary one is not.

Every secret here is made up while the test runs.
"""

from __future__ import annotations

import pytest

from agent_xt_server.domain.memory.forms_of_secrets import secret_in

MIXED = "Ab1" * 14
DIGITS = "A1B2" * 5
BASE32 = "ABCDEFGH" * 7


@pytest.mark.parametrize(
    ("text", "name"),
    [
        (f"sk-ant-{MIXED}", "a key of a model provider"),
        (f"glpat-{MIXED}", "a token of GitLab"),
        (f"ghp_{MIXED}", "a token of GitHub"),
        (f"github_pat_{MIXED}", "a token of GitHub"),
        (f"pypi-AgE{MIXED}", "a token of PyPI"),
        (f"AKIA{DIGITS[:16]}", "a key of AWS"),
        (f"AIza{MIXED[:35]}", "a key of Google"),
        (f"ya29.{MIXED}", "a key of Google"),
        (f"abc1Q~{MIXED}", "a secret of Microsoft"),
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
        (f'"client_secret": "{MIXED}"', "a password or a key"),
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
    ],
)
def test_an_ordinary_text_is_none(text: str) -> None:
    assert secret_in(text) is None
