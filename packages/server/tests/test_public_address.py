"""Behind a proxy with TLS the server knows its page, its cookie and its passkeys.

The proxy asks over plain HTTP and passes on the name that the browser asked for. So
each request here goes to ``http``, and the page behind it is one of ``https``.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.web.who_asks import SignIn

NAME = "agents.example.org"
pytestmark = pytest.mark.nobody_signed_in
PAGE = f"https://{NAME}"
PASSWORD = "a password of my own"
COOKIE = "__Host-officina_session"


@pytest.fixture
def sign_in(entrance: Entrance) -> SignIn:
    return SignIn(entrance, "officina_session", required=True)


@pytest.fixture
def public_address() -> str | None:
    return PAGE


def _browser(api: AsyncClient, name: str = NAME, page: str = PAGE) -> AsyncClient:
    app = api._transport.app  # type: ignore[attr-defined]
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url=f"http://{name}",
        headers={"Origin": page},
    )


async def _enter(browser: AsyncClient, password: str) -> Response:
    """Sign in, and keep the cookie as a browser does that sees HTTPS."""
    body = {"name": "Ada", "password": password}
    answer = await browser.post("/api/session", json=body)
    value = answer.cookies.get(COOKIE)
    if value:
        browser.headers["Cookie"] = f"{COOKIE}={value}"
    return answer


async def _ada(browser: AsyncClient, entrance: Entrance) -> None:
    made = await entrance.users.create_administrator("Ada")
    await _enter(browser, made.password)
    new = {"new_password": PASSWORD}
    assert (await browser.put("/api/me/password", json=new)).status_code == 200
    await _enter(browser, PASSWORD)


async def test_the_cookie_travels_over_tls_alone(
    api: AsyncClient, entrance: Entrance
) -> None:
    made = await entrance.users.create_administrator("Ada")
    behind = await _enter(_browser(api), made.password)
    assert behind.status_code == 200
    gone = await _browser(api).delete("/api/session")
    for answer in (behind, gone):
        name, *said = answer.headers["set-cookie"].split("; ")
        # A browser takes a cookie with this name only with all of that.
        assert name.startswith(f"{COOKIE}=")
        assert {"Secure", "Path=/", "HttpOnly"} <= set(said)
        assert not any(one.lower().startswith("domain") for one in said)
    # On the machine itself there is no TLS, and a browser would drop such a cookie.
    made = await entrance.users.give_one_time_password("Ada")
    own = _browser(api, "localhost:8400", "http://localhost:8400")
    beside = await _enter(own, made.password)
    assert beside.status_code == 200
    said = beside.headers["set-cookie"]
    assert said.startswith("officina_session=")
    assert "Path=/api" in said
    assert "secure" not in said.lower()


async def test_a_cookie_of_a_neighbour_is_not_read(
    api: AsyncClient, entrance: Entrance
) -> None:
    """The server of another name can set one for the domain above both."""
    browser = _browser(api)
    await _ada(browser, entrance)
    own = browser.headers["Cookie"]
    value = own.partition("=")[2]
    assert (await browser.get("/api/me")).status_code == 200
    for name in (
        b"officina_session",
        b"__host-officina_session",
        # A reader that cuts more than spaces off takes these for the own one.
        b"\xa0__Host-officina_session",
        b"__Host-officina_session\x85",
    ):
        theirs = name + b"=" + value.encode()
        alone = await browser.get("/api/me", headers=[(b"Cookie", theirs)])
        assert (name, alone.status_code) == (name, 401)
        both = own.encode() + b"; " + name + b"=another"
        beside = await browser.get("/api/me", headers=[(b"Cookie", both)])
        assert (name, beside.status_code) == (name, 200)


@pytest.mark.parametrize(
    ("origin", "status"),
    [
        (PAGE, 201),
        # Somebody in the network can put a page there.
        (f"http://{NAME}", 403),
        (f"{PAGE}:8443", 403),
        ("https://other.example", 403),
        ("null", 403),
    ],
)
async def test_the_page_is_the_one_with_tls(
    api: AsyncClient, entrance: Entrance, origin: str, status: int
) -> None:
    browser = _browser(api)
    await _ada(browser, entrance)
    new = {"name": "parking"}
    answer = await browser.post("/api/projects", json=new, headers={"Origin": origin})
    assert answer.status_code == status


async def test_a_passkey_belongs_to_the_public_name(
    api: AsyncClient, entrance: Entrance
) -> None:
    browser = _browser(api)
    await _ada(browser, entrance)
    body: dict[str, Any] = {"proof": {"password": PASSWORD}}
    asked = await browser.post("/api/me/second-factor/devices/begin", json=body)
    assert asked.status_code == 200
    assert asked.json()["rp"]["id"] == NAME


async def test_no_other_name_gets_an_answer(api: AsyncClient) -> None:
    for host, status in (
        (NAME, 200),
        (NAME.upper(), 200),
        ("localhost", 200),
        ("127.0.0.1:8400", 200),
        ("[::1]:8400", 200),
        # Behind another port of the name there is no TLS.
        (f"{NAME}:8400", 400),
        ("other.example", 400),
        (f"{NAME}.other.example", 400),
        ("", 400),
    ):
        answer = await api.get("/api/session", headers={"Host": host})
        assert (host, answer.status_code) == (host, status)
    # A digit, and none of a port.
    odd = [(b"Host", b"localhost:\xb2")]
    assert (await api.get("/api/session", headers=odd)).status_code == 400
