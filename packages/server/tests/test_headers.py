"""Every answer of the server carries the headers that a browser goes by."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from benethos_officina_server.web.headers import OwnHeaders


async def test_no_browser_keeps_an_answer(api: AsyncClient) -> None:
    file = (await api.post("/api/files/plan.png", content=b"\x89PNG")).json()["id"]
    stranger = AsyncClient(transport=api._transport, base_url="http://127.0.0.1")
    foreign = AsyncClient(transport=api._transport, base_url="http://other.example")
    answers = [
        await api.get("/api/projects"),
        await api.get("/api/chats"),
        await api.get(f"/api/files/{file}/content"),
        await api.get("/api/nothing"),
        await stranger.get("/api/projects"),
        await foreign.get("/api/projects"),
    ]
    assert [one.status_code for one in answers] == [200, 200, 200, 404, 401, 400]
    assert {one.headers["cache-control"] for one in answers} == {"no-store"}


async def test_an_answer_is_no_page(api: AsyncClient) -> None:
    file = (await api.post("/api/files/plan.svg", content=b"<svg/>")).json()["id"]
    told = (await api.get("/api/projects")).headers
    assert told["x-content-type-options"] == "nosniff"
    assert told["referrer-policy"] == "same-origin"
    policy = "content-security-policy"
    assert told.get_list(policy) == ["default-src 'none'; frame-ancestors 'none'"]
    # A file has a policy of its own.
    download = (await api.get(f"/api/files/{file}/content")).headers
    assert download.get_list(policy) == ["sandbox; default-src 'none'"]
    assert download.get_list("x-content-type-options") == ["nosniff"]
    assert download["referrer-policy"] == "same-origin"


async def test_a_route_can_say_something_else() -> None:
    app = FastAPI()
    app.add_middleware(OwnHeaders)

    @app.get("/")
    async def answer() -> JSONResponse:
        return JSONResponse({}, headers={"Cache-Control": "max-age=60"})

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://127.0.0.1"
    ) as browser:
        given = await browser.get("/")
    assert given.headers.get_list("cache-control") == ["max-age=60"]
