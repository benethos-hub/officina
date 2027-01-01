"""The connection to the server that all requests share."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable, Mapping
from types import TracebackType
from typing import Self, TypeVar

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

T = TypeVar("T")


class ServerError(Exception):
    """The server could not be asked or did not do what it was asked."""


class ServerAwayError(ServerError):
    """The server cannot be reached or does not answer in time."""


class AnswerError(ServerError):
    """The answer of the server cannot be read.

    It does not say what the answer was, since that can hold a secret.
    """


class RefusedError(ServerError):
    """The server refused a request. ``status`` is the code of HTTP."""

    def __init__(self, status: int, reason: str) -> None:
        super().__init__(reason)
        self.status = status


class Connection:
    """Asks the server and gives back the bytes of its answer."""

    def __init__(
        self,
        address: str = "http://127.0.0.1:8400",
        *,
        token: str | None = None,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        url = httpx.URL(address)
        # With a session the server changes something only for a request that names it
        # as its origin.
        headers = {"Origin": f"{url.scheme}://{url.netloc.decode()}"}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        self._http = httpx.AsyncClient(
            base_url=url,
            timeout=timeout,
            transport=transport,
            headers=headers,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        await self._http.aclose()

    async def _ask(
        self, method: str, path: str, body: bytes | None = None, /, **query: str | int
    ) -> bytes:
        return await self._send(method, path, body, "application/json", query)

    async def _send(
        self,
        method: str,
        path: str,
        body: bytes | None,
        kind: str,
        query: Mapping[str, str | int],
    ) -> bytes:
        try:
            answer = await self._http.request(
                method,
                path,
                params=query,
                content=body,
                headers=None if body is None else {"Content-Type": kind},
            )
        except httpx.RequestError as error:
            raise _failed(error) from None
        if not answer.is_success:
            raise RefusedError(answer.status_code, _reason(answer))
        return answer.content

    async def _parts(self, path: str) -> AsyncIterator[bytes]:
        """Return an answer in pieces, for one that can be large."""
        try:
            async with self._http.stream("GET", path) as answer:
                if not answer.is_success:
                    await answer.aread()
                    raise RefusedError(answer.status_code, _reason(answer))
                async for part in answer.aiter_bytes():
                    yield part
        except httpx.RequestError as error:
            raise _failed(error) from None


def sent(form: BaseModel) -> bytes:
    """Write a form. A field that it was not given is left out."""
    return form.model_dump_json(exclude_unset=True).encode()


def body_of(form: type[BaseModel], **fields: object) -> bytes:
    """Build the body of a request. What the API refuses is not sent."""
    try:
        return sent(form.model_validate(fields))
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False)[0]
        raise RefusedError(422, _not_valid(first["loc"][:1], first["msg"])) from None


def read(form: type[T] | TypeAdapter[T], answer: bytes) -> T:
    """Read an answer of the server, or raise ``AnswerError``."""
    adapter = form if isinstance(form, TypeAdapter) else TypeAdapter(form)
    try:
        return adapter.validate_json(answer)
    except ValidationError:
        raise AnswerError("The server answered in a form that is not known.") from None


def _failed(error: httpx.RequestError) -> ServerError:
    if isinstance(error, httpx.DecodingError):
        return AnswerError("The answer of the server is broken.")
    return ServerAwayError(f"The server cannot be reached: {type(error).__name__}.")


def _not_valid(where: Iterable[str | int], what: str) -> str:
    # What is wrong with a request as a whole names no field.
    name = ".".join(str(one) for one in where)
    return f"{f'The field {name}' if name else 'The request'} is not valid: {what}."


class _WrongField(BaseModel):
    """One of the fields that the server found wrong."""

    loc: tuple[str | int, ...]
    msg: str


class _Refusal(BaseModel):
    detail: str | tuple[_WrongField, ...]


def _reason(answer: httpx.Response) -> str:
    """Return what the server said, when it gave a reason."""
    try:
        detail = _Refusal.model_validate_json(answer.content).detail
    except ValidationError:
        detail = ()
    if isinstance(detail, str):
        return detail
    if detail:
        return " ".join(_not_valid(one.loc, one.msg) for one in detail)
    return f"The server answered with the status {answer.status_code}."
