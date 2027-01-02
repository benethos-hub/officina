"""A page of the web is fetched with a guard and becomes text.

No test here contacts a network. The names of the hosts lead where a test says,
and a stand-in answers in place of every server.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock

import httpx2
import pytest
from pydantic_ai import _ssrf

from benethos_officina_worker.shared.caller import CALLER
from benethos_officina_worker.web.pages import (
    PageError,
    checked,
    fetch,
    without_mark,
)
from benethos_officina_worker.web.text import lines_of_page, lines_of_text

PAGE = "https://pages.example/one"
# Where the names lead. Any other name leads to a public address.
NAMES = {
    "inside.example": ["10.0.0.7"],
    "both.example": ["93.184.215.14", "192.168.1.2"],
    "link.example": ["169.254.169.254"],
    "loop.example": ["::1"],
}
Answer = Callable[[httpx2.Request], httpx2.Response]


class Web:
    """Answers each request and keeps it."""

    def __init__(self) -> None:
        self.asked: list[httpx2.Request] = []
        self.answer: Answer = lambda _: _html("<p>Text.")

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        self.asked.append(request)
        return self.answer(request)


def _html(text: str, status: int = 200) -> httpx2.Response:
    headers = {"content-type": "text/html; charset=utf-8"}
    return httpx2.Response(status, content=text.encode(), headers=headers)


def _on_to(address: str) -> httpx2.Response:
    return httpx2.Response(302, headers={"location": address})


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> Web:
    web = Web()

    async def resolve(name: str) -> list[str]:
        return NAMES.get(name, ["93.184.215.14"])

    def client(**_: Any) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(transport=httpx2.MockTransport(web.respond))

    monkeypatch.setattr(_ssrf, "resolve_hostname", resolve)
    monkeypatch.setattr(_ssrf, "create_async_httpx2_client", client)
    return web


async def test_a_page_becomes_text(web: Web) -> None:
    page = await fetch(PAGE)
    assert (page.address, page.lines) == (PAGE, ["Text."])
    [request] = web.asked
    assert request.headers["host"] == "pages.example"
    assert request.headers["user-agent"] == CALLER
    # The connection goes to the address that the guard has checked.
    assert request.url.host == "93.184.215.14"


@pytest.mark.parametrize(
    "address",
    [
        "http://127.0.0.1:8400/",
        "http://localhost.example@127.0.0.1/",
        "http://[::1]/",
        "http://10.1.2.3/",
        "http://172.16.0.1/",
        "http://192.168.0.1/",
        "http://169.254.169.254/latest/",
        "http://[fe80::1]/",
        "http://[::ffff:127.0.0.1]/",
        *(f"https://{name}/" for name in NAMES),
        "https://name:word@pages.example/",
        "https://name@pages.example/",
        "ftp://pages.example/",
        "file:///etc/hosts",
        "https://",
        "https://[broken/",
    ],
)
async def test_an_address_that_leads_elsewhere_is_refused(
    address: str, web: Web
) -> None:
    with pytest.raises(PageError):
        await fetch(address)
    assert web.asked == []


@pytest.mark.parametrize("dot", [".", "\u3002", "\uff0e", "\uff61"])
async def test_a_host_with_a_dot_at_its_end_is_refused(
    dot: str, web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    look = AsyncMock()
    monkeypatch.setattr(_ssrf, "resolve_hostname", look)
    for ask in (fetch, checked):
        with pytest.raises(PageError, match="ends with a dot"):
            await ask(f"https://pages.example{dot}/a")
    look.assert_not_called()
    assert web.asked == []


async def test_a_page_that_is_marked_may_lie_inside(web: Web) -> None:
    for address in (
        "https://inside.example/",
        "http://127.0.0.1:8080/",
        "http://[::1]/",
    ):
        assert (await fetch(address, inside=True)).lines == ["Text."]
    assert len(web.asked) == 3
    # The credentials of a machine at a cloud provider lie there.
    for address in ("http://169.254.169.254/latest/", "https://link.example/"):
        with pytest.raises(PageError):
            await fetch(address, inside=True)
    assert len(web.asked) == 3


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("http://inside.example:8081/", "another port"),
        ("https://loop.example/", "another host"),
        ("http://10.0.0.7:8080/", "another host"),
    ],
)
async def test_a_page_inside_sends_on_to_no_other_service(
    target: str, reason: str, web: Web
) -> None:
    web.answer = lambda _: _on_to(target)
    with pytest.raises(PageError, match=reason):
        await fetch("http://inside.example:8080/", inside=True)
    assert len(web.asked) == 1


async def test_a_page_inside_can_send_on_to_the_encrypted_one(web: Web) -> None:
    web.answer = lambda request: (
        _html("<p>Here.")
        if request.url.scheme == "https"
        else _on_to("https://inside.example/")
    )
    page = await fetch("http://inside.example/", inside=True)
    assert (page.address, page.lines) == ("https://inside.example/", ["Here."])


async def test_a_way_on_is_followed_on_the_same_host(web: Web) -> None:
    web.answer = lambda request: (
        _html("<p>Here.") if request.url.path == "/two" else _on_to("/two")
    )
    page = await fetch("http://pages.example/one")
    assert (page.address, page.lines) == ("http://pages.example/two", ["Here."])


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("https://other.example/two", "to https://other.example/two"),
        ("https://www.pages.example/one", "to another host"),
        ("http://127.0.0.1/", "127.0.0.1"),
        ("https://inside.example/", "10.0.0.7"),
        ("ftp://pages.example/", "ftp"),
    ],
)
async def test_a_way_on_to_elsewhere_is_not_followed(
    target: str, reason: str, web: Web
) -> None:
    web.answer = lambda _: _on_to(target)
    with pytest.raises(PageError, match=reason):
        await fetch(PAGE)
    assert len(web.asked) == 1


@pytest.mark.parametrize(
    ("target", "read"),
    [
        ("/guide/a/", True),
        ("/guide/b?page=2", True),
        ("/prices", False),
        ("/guide/%2e%2e/prices", False),
        ("http://pages.example/guide/b", False),
        ("https://pages.example:8443/guide/b", False),
    ],
)
async def test_a_page_below_a_link_sends_on_below_it_alone(
    target: str, read: bool, web: Web
) -> None:
    web.answer = lambda request: (
        _on_to(target) if request.url.path == "/guide/a" else _html("<p>Here.")
    )
    page, link = "https://pages.example/guide/a", "https://pages.example/guide/"
    if read:
        assert (await fetch(page, below=link)).lines == ["Here."]
    else:
        with pytest.raises(PageError, match="not below the address of the link"):
            await fetch(page, below=link)
        assert len(web.asked) == 1


async def test_a_page_below_a_link_can_send_on_to_the_encrypted_one(web: Web) -> None:
    web.answer = lambda request: (
        _html("<p>Here.")
        if request.url.scheme == "https"
        else _on_to(f"https://pages.example{request.url.path}")
    )
    link = "http://pages.example/guide/"
    page = await fetch(f"{link}a", below=link)
    assert (page.address, page.lines) == ("https://pages.example/guide/a", ["Here."])


@pytest.mark.parametrize("kind", ["text/html", "text/plain"])
async def test_a_page_says_where_its_links_lead(kind: str, web: Web) -> None:
    """They count from the address at which the page was found."""
    text = '<a href="b">B</a> https://pages.example/c'
    found = httpx2.Response(200, text=text, headers={"content-type": kind})
    web.answer = lambda request: (
        found if request.url.path == "/guide/" else _on_to("/guide/")
    )
    page = await fetch("https://pages.example/guide")
    found_at = "guide/b" if kind == "text/html" else "c"
    assert [one.address for one in page.targets] == [
        f"https://pages.example/{found_at}"
    ]


async def test_a_way_on_carries_no_name_and_no_password(web: Web) -> None:
    web.answer = lambda request: (
        _html("<p>Here.")
        if request.url.path == "/two"
        else _on_to("https://name:word@pages.example/two")
    )
    await fetch(PAGE)
    assert "authorization" not in web.asked[1].headers
    assert not web.asked[1].url.userinfo


async def test_a_page_sends_on_three_times_at_most(web: Web) -> None:
    web.answer = lambda _: _on_to("/again")
    with pytest.raises(PageError, match="Too many redirects"):
        await fetch(PAGE)
    assert len(web.asked) == 4


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (_html("", 404), "status 404"),
        (_html("<p>" + "a" * 2_000_000), "maximum size"),
        (_html("<script>show()</script>"), "holds no text"),
        (
            httpx2.Response(200, content=b"%PDF", headers={"content-type": "app/pdf"}),
            "no text but app/pdf",
        ),
        (
            httpx2.Response(
                200, content=b"a", headers={"content-type": "text/html; charset=rot_13"}
            ),
            "letters cannot be read",
        ),
    ],
)
async def test_what_cannot_be_read_says_why(
    answer: httpx2.Response, reason: str, web: Web
) -> None:
    web.answer = lambda _: answer
    with pytest.raises(PageError, match=reason):
        await fetch(PAGE)


@pytest.mark.parametrize("name", ["punycode", "PunyCode", "idna"])
async def test_a_slow_set_of_letters_is_not_used(name: str, web: Web) -> None:
    headers = {"content-type": f"text/html; charset={name}"}
    content = "<p>Gr\u00fcn".encode()
    web.answer = lambda _: httpx2.Response(200, content=content, headers=headers)
    assert (await fetch(PAGE)).lines == ["Gr\u00fcn"]


async def test_a_server_that_fails_gives_one_sentence(web: Web) -> None:
    def fail(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("private words")

    web.answer = fail
    with pytest.raises(PageError) as failure:
        await fetch(PAGE)
    assert "private" not in str(failure.value)


async def test_without_the_guard_no_page_is_read(
    web: Web, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "pydantic_ai._ssrf", None)
    with pytest.raises(PageError, match="no safe way"):
        await fetch(PAGE)
    assert web.asked == []


def test_a_page_keeps_its_text_and_its_lines() -> None:
    html = """
    <html><head><title>A
      title</title><style>p {}</style></head><body>
    <nav><ul><li>Home</li></ul><nav>In it</nav></nav>
    <h1>Release &amp; notes</h1><p>One   <b>two</b>
    three.<br>Four.</p>
    <ul><li>First<li>Second</ul>
    <pre>def f():
        return 1</pre>
    <table><tr><td>a</td><td>b</td></tr></table>
    <script>if (a < b) { hide() }</script>End.
    """
    assert lines_of_page(html) == [
        "A title",
        "Release & notes",
        "One two three.",
        "Four.",
        "- First",
        "- Second",
        "def f():",
        "        return 1",
        " | a | b",
        "End.",
    ]


def test_a_long_line_is_parted() -> None:
    lines = lines_of_text("a" * 4_500 + "\n\n  b\x00 ")
    assert [len(line) for line in lines] == [2_000, 2_000, 500, 4]


def test_a_title_that_is_not_closed_is_parted_too() -> None:
    lines = lines_of_page("<title>" + "word " * 2_000)
    assert [len(line) for line in lines] == [2_000, 2_000, 2_000, 2_000, 1_999]


def test_a_mark_in_a_page_names_no_other_page() -> None:
    assert without_mark(f" {PAGE}#part ") == PAGE
