"""No text shows the credential for a remote, in whatever form a program writes it."""

from __future__ import annotations

import secrets
import tracemalloc
from base64 import b64encode, encodebytes, urlsafe_b64encode
from typing import Any
from urllib.parse import quote

import pytest
from pydantic import SecretStr
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.models.test import TestModel
from pydantic_ai.toolsets import FunctionToolset
from pydantic_ai.usage import RunUsage

from benethos_officina_common.messaging.credentials import Credential
from benethos_officina_worker.shared.signing_in import SignIn
from benethos_officina_worker.tools.striking import Struck
from benethos_officina_worker.tools.surroundings import Surroundings

ADDRESS = "https://git.example.org/one/parking.git"
# Made anew for each run of the tests. It holds signs that an address writes otherwise.
SECRET = f"{secrets.token_hex(16)}/+?{secrets.token_hex(16)}"
PAIR = f"one:{SECRET}"
SIGN_IN = SignIn(ADDRESS, Credential(user="one", secret=SecretStr(SECRET)))


def _spaced(data: bytes) -> str:
    """Write bytes as the program xxd does, without the text beside them."""
    lines = [data[at : at + 16].hex(" ", 2) for at in range(0, len(data), 16)]
    return "\n".join(f"{at * 16:08x}: {line}" for at, line in enumerate(lines))


@pytest.mark.parametrize(
    "form",
    [
        SECRET,
        PAIR,
        b64encode(PAIR.encode()).decode(),
        urlsafe_b64encode(PAIR.encode()).decode(),
        *(b64encode(b"a" * more + SECRET.encode()).decode() for more in range(1, 4)),
        quote(SECRET, safe=""),
        SECRET.encode().hex(),
        SECRET.encode().hex().upper(),
        "\n".join(SECRET),
    ],
    # The secret is made up anew in every process, so it cannot name its case.
    ids=[
        "as-it-is",
        "with-the-user",
        "base64",
        "base64-for-addresses",
        "base64-after-one",
        "base64-after-two",
        "base64-after-three",
        "in-an-address",
        "hex",
        "hex-in-capitals",
        "one-a-line",
    ],
)
def test_every_usual_form_is_struck(form: str) -> None:
    assert SIGN_IN.holds(f"before {form} after".encode())
    before, after = SIGN_IN.strike(f"before {form} after").split("[credential]")
    assert before.startswith("before ")
    assert after.endswith(" after")
    # The name of the user stays, and signs that belong to a neighbour in part.
    assert len(before + after) <= len("before one:==== after")


@pytest.mark.parametrize(
    ("text", "size", "slack"),
    [
        (SIGN_IN.file.decode(), 1, 0),
        (encodebytes(SIGN_IN.file).decode(), 4 / 3, 4),
        # Each line begins with a number. A short rest of the first and of the last
        # line stays.
        (_spaced(SIGN_IN.file), 2, 22),
    ],
)
def test_the_file_of_settings_is_struck(text: str, size: float, slack: int) -> None:
    left = SIGN_IN.strike(text).replace("[credential]", "")
    hidden = len("".join(text.split())) - len("".join(left.split()))
    assert hidden >= len(b64encode(PAIR.encode())) * size - slack


@pytest.mark.parametrize("cut", [12, 20, 30])
def test_a_piece_at_the_end_of_a_cut_text_is_struck(cut: int) -> None:
    for form in (SECRET, b64encode(PAIR.encode()).decode()):
        assert SIGN_IN.strike(f"a {form[:cut]}") == "a [credential]"
        assert SIGN_IN.strike(f"{form[-cut:]} b") == "[credential] b"


def test_a_file_that_is_no_text_is_looked_at() -> None:
    noise = bytes(range(256)) * 8_000
    assert not SIGN_IN.holds(noise)
    assert SIGN_IN.holds(noise + SECRET.encode() + noise)
    assert not SIGN_IN.holds(b"")


def test_a_large_file_takes_little_memory() -> None:
    content = secrets.token_bytes(2_000_000)
    tracemalloc.start()
    try:
        assert not SIGN_IN.holds(content)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 10_000_000


def test_another_text_stays_as_it_is() -> None:
    text = f"  {ADDRESS}\n\tone:other {secrets.token_hex(40)}\n"
    assert SIGN_IN.strike(text) == text
    assert SIGN_IN.strike("") == ""
    assert SIGN_IN.strike(f"{SECRET} and {SECRET}") == "[credential] and [credential]"


async def test_the_error_of_a_tool_is_struck() -> None:
    def fails() -> str:
        raise ToolFailed("It says token.")

    no_tree: Any = None
    around = Surroundings(
        None, no_tree, strike=lambda text: text.replace("token", "***")
    )
    context = RunContext(deps=around, model=TestModel(), usage=RunUsage())
    struck = Struck(FunctionToolset([fails]))
    tools = await struck.get_tools(context)
    with pytest.raises(ToolFailed) as failed:
        await struck.call_tool("fails", {}, context, tools["fails"])
    assert failed.value.message == "It says ***."
    # The first error would show the credential in a trace.
    assert failed.value.__cause__ is None
    assert failed.value.__suppress_context__
