"""Whatever goes wrong with a request, the client raises a ``ServerError``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from traceback import format_exception
from typing import Any

import httpx
import pytest

from benethos_officina_client import AnswerError, Client, RefusedError
from benethos_officina_common.users import Proof


def _client(answer: httpx.Response | None = None) -> Client:
    """A client whose server gives this answer. Without one it is not to be asked."""

    def give(_: httpx.Request) -> httpx.Response:
        assert answer is not None, "the server was asked"
        return answer

    return Client(transport=httpx.MockTransport(give))


@pytest.mark.parametrize("given", [{}, {"code": "123456", "recovery_code": "one-two"}])
async def test_a_form_that_is_wrong_as_a_whole_is_refused(
    given: dict[str, Any],
) -> None:
    async with _client() as client:
        with pytest.raises(RefusedError, match="^The request is not valid: ") as error:
            await client.show_second_factor(**given)
    assert error.value.status == 422


async def test_an_answer_in_another_form_is_said_without_its_text() -> None:
    proof = Proof(password="any")
    async with _client(httpx.Response(200, json={"token": "made-up"})) as client:
        with pytest.raises(AnswerError) as model:
            await client.make_token("one", 7, proof)
        with pytest.raises(AnswerError) as several:
            await client.runs()
    for error in (model.value, several.value):
        assert "made-up" not in "".join(format_exception(error))


async def test_an_answer_that_is_broken_is_said_to_be() -> None:
    def give(_: httpx.Request) -> httpx.Response:
        async def broken() -> AsyncIterator[bytes]:
            yield b"no gzip"

        return httpx.Response(
            200, headers={"Content-Encoding": "gzip"}, content=broken()
        )

    async with Client(transport=httpx.MockTransport(give)) as client:
        with pytest.raises(AnswerError, match="is broken"):
            await client.runs()


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ({"detail": "There is no such run."}, "There is no such run."),
        (
            {
                "detail": [
                    {"type": "missing", "loc": ["body", "links", 0], "msg": "Missing"},
                    {"type": "less", "loc": ["query", "most"], "msg": "Too many"},
                ]
            },
            "The field body.links.0 is not valid: Missing. "
            "The field query.most is not valid: Too many.",
        ),
        ({"detail": []}, "The server answered with the status 422."),
        ({"detail": {"loc": 1}}, "The server answered with the status 422."),
        (["no detail"], "The server answered with the status 422."),
    ],
    ids=str,
)
async def test_the_reason_of_the_server_is_passed_on(said: object, reason: str) -> None:
    async with _client(httpx.Response(422, json=said)) as client:
        with pytest.raises(RefusedError) as error:
            await client.runs()
    assert (str(error.value), error.value.status) == (reason, 422)
