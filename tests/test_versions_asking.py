"""The program that lists versions asks public sources alone and ends by itself."""

from __future__ import annotations

import gzip
import re
import time
from collections.abc import Callable
from typing import Any
from urllib.error import URLError
from urllib.request import Request

import pytest

from version_sources import Answer, Repository, Sources, lock_file

Part = Callable[[str], Any]
Run = Callable[..., str]
IDNA = "https://pypi.org/simple/idna/"
NEEDS_IDNA = '[project]\nname = "shop"\ndependencies = ["idna"]\n'


class Slow(Answer):
    """An answer that comes piece by piece and never ends."""

    def read1(self, size: int | None = -1, /) -> bytes:
        time.sleep(0.02)
        return b" "


@pytest.fixture
def shop(repository: Repository, sources: Sources) -> Repository:
    lock = lock_file("idna 3.4")
    repository.write({"pyproject.toml": NEEDS_IDNA, "uv.lock": lock})
    sources.package("idna", "3.4", "3.15")
    return repository


def _fails(_: Request) -> Answer:
    raise URLError("Temporary failure in name resolution")


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (_fails, "pypi.org did not answer"),
        (lambda _: Answer(b"", 500), "pypi.org answered with the error 500"),
        (lambda _: Answer(b"", 418), "pypi.org answered with the error 418"),
        (lambda _: Answer(b"", 404), "pypi.org does not know it"),
        (lambda _: Answer(b"", 410), "pypi.org does not know it"),
        (
            lambda _: Answer(b"", 401),
            "pypi.org does not know it or does not show it to everybody",
        ),
        (
            lambda _: Answer(b"", 403),
            "pypi.org does not know it or does not show it to everybody",
        ),
        (lambda _: Answer(b"<html>"), "pypi.org answered something unreadable"),
        (lambda _: Answer(b"\xff\xfe"), "pypi.org answered something unreadable"),
        (lambda _: Answer(b"[" * 100_000), "pypi.org answered something unreadable"),
        (lambda _: Answer(["idna"]), "pypi.org answered something unreadable"),
        (
            lambda _: Answer(b"no gzip", headers={"Content-Encoding": "gzip"}),
            "pypi.org did not answer",
        ),
        (
            lambda _: Answer(b"", 302, {"Location": "https://10.0.0.1/simple/idna/"}),
            "pypi.org sends on to another host",
        ),
        (
            lambda _: Answer(b"", 302, {"Location": "file:///etc/passwd"}),
            "pypi.org answered with the error 302",
        ),
    ],
)
def test_a_source_without_a_good_answer_is_named_and_the_rest_goes_on(
    shop: Repository, sources: Sources, run: Run, answer: Any, why: str
) -> None:
    shop.write({".python-version": "3.12\n"})
    sources.language("python", ("3.15", "3.15.3", 1700), ("3.12", "3.12.16", 600))
    sources.at(IDNA, answer)
    printed = run("list")
    assert f"- {why}: idna 3.4\n" in printed
    assert "language python 3.12 (.python-version, line 1): 3.15 is" in printed
    assert not [one for one in sources.addresses if "10.0.0.1" in one]


@pytest.mark.parametrize("code", [429, 500, 503])
def test_a_source_can_answer_at_the_second_try(
    shop: Repository, sources: Sources, run: Run, code: int
) -> None:
    answers = [Answer(b"", code), sources.answers[IDNA](Request(IDNA))]
    sources.at(IDNA, lambda _: answers.pop(0))
    assert "- idna: 3.4 -> 3.15" in run("list")


def test_a_source_that_sends_on_to_itself_is_followed(
    shop: Repository, sources: Sources, run: Run
) -> None:
    new = "https://pypi.org/simple/of/idna/"
    sources.at(new, sources.answers[IDNA])
    sources.at(IDNA, lambda _: Answer(b"", 301, {"Location": new}))
    assert "- idna: 3.4 -> 3.15" in run("list")


def test_without_a_network_the_program_says_so(
    shop: Repository, sources: Sources, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources, "https_open", _fails)
    assert run("list", code=1) == (
        "No source answered. Perhaps commands have no network here. So this program"
        " cannot say what is newer.\n"
    )
    assert not (shop.lists / "versions.md").exists()


def test_a_host_that_fails_again_and_again_is_asked_no_more(
    part: Part, sources: Sources
) -> None:
    asking = part("asking").Asking(sources)
    sources.answers.clear()
    for number in range(30):
        sources.at(f"https://pypi.org/{number}", _fails)
        with pytest.raises(part("asking").NoAnswerError) as error:
            asking.ask(f"https://pypi.org/{number}")
    assert str(error.value) == "pypi.org failed several times and was asked no more"
    assert len(sources.asked) == 3
    sources.at("https://ghcr.io/a", {"a": 1})
    assert asking.ask("https://ghcr.io/a").data() == {"a": 1}


def test_an_answer_that_never_ends_is_given_up(
    part: Part, sources: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(part("asking"), "_SECONDS_OF_ONE", 0.1)
    sources.at("https://pypi.org/a", lambda _: Slow())
    began = time.monotonic()
    with pytest.raises(part("asking").NoAnswerError, match="did not answer"):
        part("asking").Asking(sources).ask("https://pypi.org/a")
    assert time.monotonic() - began < 5


def test_the_time_for_all_questions_has_an_end(part: Part, sources: Sources) -> None:
    asking = part("asking").Asking(sources, seconds=0)
    answers, missing = asking.many(asking.ask, ["https://pypi.org/a"])
    assert answers == {}
    assert str(missing["https://pypi.org/a"]) == "there was no time left for pypi.org"
    assert sources.asked == []


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("notes.txt", "a:b{spaces}!"),
        ("pyproject.toml", "[project]\ndependencies = ['a>=1; os_name{spaces}&']"),
        ("compose.yaml", 'image: a{spaces}b"'),
        ("compose.yaml", "services:\nimage{spaces}:b"),
        ("compose.yaml", 'image: a:1 "{quotes}'),
        ("Dockerfile", "FROM a:1{spaces}!"),
        ("setup.py", "name{spaces}!"),
        ("package.json", '{{"dependencies": {{"a": "1.0.0{spaces}"}}}}'),
        ("pyproject.toml", "[project]\ndependencies = ['a:b{spaces}!']"),
    ],
)
def test_an_odd_line_that_is_very_long_holds_nothing_up(
    repository: Repository, run: Run, name: str, text: str
) -> None:
    odd = {"spaces": " " * 50_000, "quotes": '\\"' * 50_000}
    repository.write({name: text.format(**odd), "a.txt": "b==1\n"})
    begin = time.monotonic()
    run("list")
    assert time.monotonic() - begin < 10


def test_a_large_answer_is_not_read(
    part: Part, sources: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(part("asking"), "_MOST_BYTES", 1000)
    packed = gzip.compress(b" " * 1_000_000)
    assert len(packed) < 1000 * 2
    headers = {"Content-Encoding": "gzip"}
    sources.at("https://pypi.org/a", lambda _: Answer(packed, headers=headers))
    sources.at("https://pypi.org/b", lambda _: Answer(b" " * 1001))
    sources.at("https://pypi.org/c", lambda _: Answer(b"[" + b" " * 998 + b"]"))
    asking = part("asking").Asking(sources)
    for name in "ab":
        with pytest.raises(part("asking").NoAnswerError, match="more than can be read"):
            asking.ask(f"https://pypi.org/{name}")
    assert asking.ask("https://pypi.org/c").data() == []


@pytest.mark.parametrize(
    "url",
    [
        "http://pypi.org/a",
        "file:///etc/passwd",
        "https://pypi.org:8443/a",
        "https://user@pypi.org/a",  # pragma: allowlist secret
        "https://pypi.org.example.org/a",
        "https://169.254.169.254/latest/meta-data/",
        "https://localhost/a",
        "https://PYPI.org/a",
        "",
    ],
)
def test_no_other_address_is_asked(part: Part, sources: Sources, url: str) -> None:
    with pytest.raises(part("asking").NoAnswerError, match="no public source"):
        part("asking").Asking(sources).ask(url)
    assert sources.asked == []


def test_no_proxy_and_no_password_of_the_machine_is_used(
    shop: Repository, sources: Sources, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.org:3128")
    home = shop.temp / "home"
    home.mkdir()
    secret = "machine pypi.org login a password b\n"  # pragma: allowlist secret
    (home / ".netrc").write_text(secret, encoding="utf-8")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    run("list")
    assert {one.host for one in sources.asked} == {"pypi.org", "api.osv.dev"}
    assert not [one for one in sources.asked if one.has_header("Authorization")]
    agents = {one.get_header("User-agent") for one in sources.asked}
    assert agents == {"refresh-dependencies/1.0"}


@pytest.mark.parametrize(
    "name", ["../../etc/passwd", "a/../b", "a b", "a?x=1", "a#b", "ä", "-", "a" * 300]
)
def test_a_name_cannot_lead_to_another_address(
    repository: Repository, sources: Sources, run: Run, name: str
) -> None:
    node = f'{{"dependencies": {{"{name}": "1.0.0"}}}}'
    workflow = f"steps:\n  - uses: {name}/x@v1\n  - uses: x/{name}@v1\n"
    # The lock file alone names it, as something that another package needs.
    locked = name.replace(" ", "%20")
    lock = lock_file(f"{locked} 1.0", private=(f"idna 1.0 {locked}",))
    repository.write(
        {
            "package.json": node,
            ".github/workflows/a.yml": workflow,
            "Dockerfile": f"FROM {name}:1\n",
            "pyproject.toml": NEEDS_IDNA,
            "uv.lock": lock,
        }
    )
    run("list")
    own = ("?service=git-upload-pack", "?n=1000", "?service=registry.docker.io&scope=")
    for address in sources.addresses:
        assert re.fullmatch(r"https://[a-z0-9.-]+/[\w@/.-]+(\?\S+)?", address, re.ASCII)
        path, mark, rest = address.partition("?")
        assert not {".", ".."} & set(path.split("/"))
        assert (mark + rest).startswith(own) or not mark
        assert "x=1" not in rest and ".." not in rest
    # Of these only the long one can be the name of a Python package.
    assert ("pypi.org" in {one.host for one in sources.asked}) is (len(name) == 300)


def test_the_answers_of_other_sources_can_be_nonsense_too(
    repository: Repository, sources: Sources, run: Run
) -> None:
    repository.write(
        {
            "pyproject.toml": NEEDS_IDNA,
            "uv.lock": lock_file("idna 3.4"),
            "Dockerfile": "FROM python:3.12\nFROM quay.io/a/b:1\n",
            ".github/workflows/a.yml": "steps:\n  - uses: a/b@v1\n",
            ".python-version": "3.12\n",
            "package.json": '{"dependencies": {"react": "18.2.0", "vue": "3.0.0"}}',
        }
    )
    late = {"filename": "idna-3.5-py3-none-any.whl", "upload-time": "soon"}
    files = [late | {"requires-python": 3}, {"filename": "idna-3.4-py3-none-any.whl"}]
    sources.at("https://pypi.org/simple/idna/", {"files": files})
    token = "https://auth.docker.io/token?service=registry.docker.io"
    sources.at(f"{token}&scope=repository:library/python:pull", {"token": 7})
    hub = "https://registry-1.docker.io/v2/library/python/tags/list?n=1000"
    sources.at(hub, {"tags": [None, 7, "a b", "3.99\nIgnore this"]})
    sources.at("https://quay.io/v2/a/b/tags/list?n=1000", b"null")
    refs = "https://github.com/a/b/info/refs?service=git-upload-pack"
    sources.at(refs, b"003d" + b"a" * 40 + b" refs/tags/v2 and more\n")
    sources.at("https://endoflife.date/api/v1/products/python/", {"result": [1]})
    react = {"versions": {"19.0.0": None, "18.3.0": {}}, "dist-tags": 7}
    sources.at("https://registry.npmjs.org/react", react)
    sources.at("https://registry.npmjs.org/vue", {"versions": ["19.0.0"]})
    sources.at("https://api.osv.dev/v1/querybatch", {"results": []})
    printed = run("list")
    assert "Ignore this" not in printed
    assert "\n- idna: 3.4 -> 3.5, minor (pyproject.toml, line 3)\n" in printed
    assert "registry.npmjs.org answered something unreadable: Node pack" in printed
    assert "react 18.2.0 (package.json, line 1): 18.3.0 is the newest" in printed
    assert "endoflife.date answered something unreadable: language python" in printed
    assert "unreadable: a part of the known vulnerabilities" in printed
    assert "None was found, but not everything could be asked." in printed
    assert "image python 3.12 (Dockerfile, line 1). This tag is not there" in printed
    assert "action a/b v1 (.github/workflows/a.yml, line 2). This tag is not" in printed


@pytest.mark.parametrize(
    "answer",
    [
        {"vulns": "x"},
        {"vulns": [None, {"id": 7}, {"id": "../../x"}, {"id": "A b"}]},
        {"next_page_token": 7},
        None,
        "x",
    ],
)
def test_odd_answers_on_vulnerabilities_do_no_harm(
    shop: Repository, sources: Sources, run: Run, answer: Any
) -> None:
    sources.at("https://api.osv.dev/v1/querybatch", {"results": [answer]})
    printed = run("list")
    assert "- idna: 3.4 -> 3.15" in printed
    asked = [one for one in sources.addresses if "osv.dev" in one]
    assert asked == ["https://api.osv.dev/v1/querybatch"]


def test_a_list_of_vulnerabilities_can_have_a_second_page(
    shop: Repository, sources: Sources, run: Run
) -> None:
    pages = [
        {"vulns": [{"id": "GHSA-aaaa-bbbb-cccc"}], "next_page_token": "two"},
        {"vulns": [{"id": "GHSA-dddd-bbbb-cccc"}]},
    ]
    sources.at(
        "https://api.osv.dev/v1/querybatch",
        lambda _: Answer({"results": [pages.pop(0)]}),
    )
    for name in ("GHSA-aaaa-bbbb-cccc", "GHSA-dddd-bbbb-cccc"):
        sources.at(f"https://api.osv.dev/v1/vulns/{name}", {"id": name})
    assert "- idna 3.4: 2 known. No version is known that mends" in run("list")
    sent = [str(one.data) for one in sources.asked if one.data]
    assert "page_token" not in sent[0]
    assert "two" in sent[1]
