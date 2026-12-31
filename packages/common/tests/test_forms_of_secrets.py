"""A text with the form of a secret is told and struck, and an ordinary one is not.

Every secret here is made up while the test runs.
"""

from __future__ import annotations

import json
import time

import pytest

from benethos_officina_common.forms_of_secrets import STRUCK, secret_in, strike_secrets

MIXED = "Ab1" * 14
VALUE = MIXED[:9]
DIGITS = "A1B2" * 5
BASE32 = "ABCDEFGH" * 7


HAS_THE_FORM = pytest.mark.parametrize(
    ("text", "name"),
    [
        (f"sk-ant-{MIXED}", "a key of a model provider"),
        (f"glpat-{MIXED}", "a token of GitLab"),
        (f"glrt-{MIXED}", "a token of GitLab"),
        (f"gldt-{MIXED}", "a token of GitLab"),
        (f"glptt-{MIXED}", "a token of GitLab"),
        (f"glcbt-{MIXED}", "a token of GitLab"),
        (f"ghp_{MIXED}", "a token of GitHub"),
        (f"gho_{MIXED}", "a token of GitHub"),
        (f"ghu_{MIXED}", "a token of GitHub"),
        (f"ghs_{MIXED}", "a token of GitHub"),
        (f"ghr_{MIXED}", "a token of GitHub"),
        (f"github_pat_{MIXED}", "a token of GitHub"),
        (f"pypi-AgE{MIXED}", "a token of PyPI"),
        (f"ofct_{MIXED}", "a token of Officina"),
        (f"hf_{MIXED}", "a token of a registry"),
        (f"npm_{MIXED[:36]}", "a token of a registry"),
        (f"dckr_pat_{MIXED}", "a token of a registry"),
        (f"AKIA{DIGITS[:16]}", "a key of AWS"),
        (f"ASIA{DIGITS[:16]}", "a key of AWS"),
        (f"AIza{MIXED[:35]}", "a key of Google"),
        (f"AQ.{MIXED}", "a key of Google"),
        (f"GOCSPX-{MIXED}", "a key of Google"),
        (f"ya29.{MIXED}", "a key of Google"),
        (f"1//0{MIXED}", "a key of Google"),
        (f"abc1Q~{MIXED}", "a secret of Microsoft"),
        (f"AccountKey={MIXED}==", "a secret of Microsoft"),
        (f"SG.{MIXED[:22]}.{MIXED}", "a key of SendGrid"),
        (f"xoxb-{MIXED}", "a token of Slack"),
        (f"xapp-1-{MIXED}", "a token of Slack"),
        (f"sk_live_{MIXED}", "a key of Stripe"),
        (f"rk_test_{MIXED}", "a key of Stripe"),
        (f"whsec_{MIXED}", "a key of Stripe"),
        (f"SU{BASE32}", "a seed of NATS"),
        ("-----BEGIN OPENSSH " + "PRIVATE KEY-----", "a private key"),
        (f"eyJ{MIXED}.{MIXED}.{MIXED}", "a JSON web token"),
        (f"otpauth://totp/a?secret={BASE32}", "a second factor"),
        (f"Authorization: Bearer {MIXED}", "a header that signs in"),
        (f"authorization: basic {MIXED}==", "a header that signs in"),
        (f"Authorization: Token {MIXED}", "a header that signs in"),
        (f"Authorization: ApiKey {MIXED}", "a header that signs in"),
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
        (f"Kennwort: {VALUE}", "a password or a key"),
        (f"The passphrase is {VALUE}", "a password or a key"),
        (f"DB_PASS: {VALUE}", "a password or a key"),
        (f"DB_PASS2={VALUE}", "a password or a key"),
        (f"pwd = {VALUE}", "a password or a key"),
        (f"api-key: {VALUE}", "a password or a key"),
        (f"apikey={VALUE}", "a password or a key"),
        (f"session_key: {VALUE}", "a password or a key"),
        (f"https://{MIXED}@git.example.org/a.git", "an address with a token"),
    ],
)
IS_ORDINARY = pytest.mark.parametrize(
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


@HAS_THE_FORM
def test_the_form_of_a_secret_is_told(text: str, name: str) -> None:
    assert secret_in(f"The server says: {text}") == name


@IS_ORDINARY
def test_an_ordinary_text_is_none(text: str) -> None:
    assert secret_in(text) is None


@HAS_THE_FORM
def test_what_is_told_is_struck(text: str, name: str) -> None:
    struck = strike_secrets(f"The server says: {text}\nAnd it goes on.")
    assert f"{STRUCK}{name}]" in struck
    assert struck.startswith("The server says: ")
    assert struck.endswith("\nAnd it goes on.")
    assert all(one not in struck for one in (VALUE, DIGITS[:16], BASE32))


@IS_ORDINARY
def test_an_ordinary_text_stays_as_it_is(text: str) -> None:
    assert strike_secrets(text) == text
    assert strike_secrets(json.dumps({"one": f"{text}\n{text}"})) == json.dumps(
        {"one": f"{text}\n{text}"}
    )


@pytest.mark.parametrize(
    "part",
    ["password of ", "password is ", "token of the new test database of ann ", "a."],
)
def test_a_long_text_costs_little_time(part: str) -> None:
    """A note has up to 8,000 characters. The limit leaves room for a slow machine."""
    begun = time.process_time()
    assert secret_in(part * (8_000 // len(part))) is None
    assert time.process_time() - begun < 1


@pytest.mark.parametrize(
    "part",
    [
        "password of ",
        "token=a;",
        "curl ",
        "eyJ-",
        "password|",
        "BEGIN " + "PRIVATE KEY.",
    ],
)
def test_striking_an_awkward_text_costs_little_time(part: str) -> None:
    """A text of an event has up to 16,000 characters."""
    begun = time.process_time()
    strike_secrets(part * (16_000 // len(part)))
    assert time.process_time() - begun < 3


def test_only_the_value_of_a_password_is_struck() -> None:
    struck = f"{STRUCK}a password or a key]"
    said = (
        "The password of the test database is {0} now.\nDB_PASSWORD={0}\nDB_NAME=a1\n"
    )
    assert strike_secrets(said.format(VALUE)) == said.format(struck)


def test_every_secret_of_a_text_is_struck() -> None:
    text = f"a ghp_{MIXED} and sk-{MIXED}, Bearer {MIXED} or ghp_{MIXED}."
    assert strike_secrets(text) == (
        f"a {STRUCK}a token of GitHub] and {STRUCK}a key of a model provider],"
        f" {STRUCK}a header that signs in] or {STRUCK}a token of GitHub]."
    )


def test_two_forms_at_one_place_leave_one_mark() -> None:
    """The token stands inside of the address."""
    token = f"ghp_{MIXED}"
    assert strike_secrets(f"token=https://user:{token}@git.example/one") == (
        f"token={STRUCK}an address with a password]git.example/one"
    )


@pytest.mark.parametrize("times", [1, 2, 3])
def test_a_secret_in_json_is_struck(times: int) -> None:
    """The JSON stays valid, and what stands beside the secret stays."""
    lines = f"DB_PASSWORD={VALUE}\nDB_NAME=yard2\nAKIA{DIGITS[:16]}\n"
    value: object = {"password": VALUE, "content": lines, "name": "one2three"}
    text = json.dumps(value)
    for _ in range(times - 1):
        text = json.dumps({"content": text})
    read = strike_secrets(text)
    for _ in range(times - 1):
        read = json.loads(read)["content"]
    password = f"{STRUCK}a password or a key]"
    assert json.loads(read) == {
        "password": password,
        "content": f"DB_PASSWORD={password}\nDB_NAME=yard2\n{STRUCK}a key of AWS]\n",
        "name": "one2three",
    }


FIRST_LINE = "-----BEGIN OPENSSH " + "PRIVATE KEY-----"
LAST_LINE = "-----END OPENSSH " + "PRIVATE KEY-----"


@pytest.mark.parametrize("in_json", [False, True])
def test_a_private_key_is_struck_as_a_whole(in_json: bool) -> None:
    key = f"{FIRST_LINE}\n{MIXED}\n{MIXED}==\n"
    whole, cut = f"a {key}{LAST_LINE} b", f"a {key}"
    if in_json:
        whole, cut = json.dumps(whole), json.dumps(cut)
    mark = f"{STRUCK}a private key]"
    assert strike_secrets(whole).strip('"') == f"a {mark} b"
    assert strike_secrets(cut).strip('"') == f"a {mark}"


def test_a_numbered_private_key_is_struck_as_a_whole() -> None:
    lines = [FIRST_LINE, MIXED, MIXED, LAST_LINE, "The end."]
    numbered = "\n".join(f"{at:6}\t{line}" for at, line in enumerate(lines, 1))
    first, last = strike_secrets(numbered).splitlines()
    assert first == f"     1\t{STRUCK}a private key]"
    assert last == "     5\tThe end."


def test_a_first_line_alone_leaves_the_text_behind_it() -> None:
    text = f"A file with {FIRST_LINE} is refused, and nobody sees more of it."
    assert strike_secrets(text) == (
        f"A file with {STRUCK}a private key] is refused, and nobody sees more of it."
    )
