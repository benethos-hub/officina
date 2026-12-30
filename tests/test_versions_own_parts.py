"""What a repository itself is called or makes is asked for nowhere."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from version_sources import Repository, Sources, lock_file

Part = Callable[[str], Any]
Run = Callable[..., str]
WHY = "it is a part of this repository"
WHY_BUILT = "a service of this repository builds it"


def _said(sources: Sources) -> str:
    """Return everything that went out to a source."""
    bodies = [one.data for one in sources.asked if isinstance(one.data, bytes)]
    return "\n".join([*sources.addresses, *(one.decode() for one in bodies)])


def _own_parts(printed: str, why: str = WHY) -> list[str]:
    """Return what the list names as a part of the repository."""
    begin = f"- {why}: "
    (line,) = [one for one in printed.splitlines() if one.startswith(begin)]
    return line.removeprefix(begin).split("), ")


def test_an_image_that_a_service_builds_is_asked_for_nowhere(
    repository: Repository, sources: Sources, run: Run
) -> None:
    repository.write(
        {
            "compose.yaml": """\
services:
  api:
    image: secret-shop-api:1.4.0

    # It is made here.
    environment:
      image: other
    build:
      context: .
  page:
    build: page
    ports:
    - "80:80"
    image: "docker.io/secret-shop/page:${TAG:-2.0}"
  store:
    image: postgres:16.1
""",
            # Nothing beside the name says here that it is made in the same place.
            "deploy/api.yaml": """\
spec:
  containers:
  - name: api
    image: docker.io/library/secret-shop-api:1.3.9
  - name: page
    image: secret-shop/page:1.9
""",
            "tests/Dockerfile": "FROM secret-shop-api:1.4.0\nFROM python:3.12\n",
        }
    )
    sources.image("library/postgres", "16.1", "19.0")
    sources.image("library/python", "3.12", "3.14")
    printed = run("list")
    assert "secret" not in _said(sources)
    assert _own_parts(printed, WHY_BUILT) == [
        "image secret-shop-api 1.4.0 (tests/Dockerfile, line 1",
        "image secret-shop-api 1.4.0 (compose.yaml, line 3",
        "image docker.io/secret-shop/page 2.0 (compose.yaml, line 14",
        "image docker.io/library/secret-shop-api 1.3.9 (deploy/api.yaml, line 4",
        "image secret-shop/page 1.9 (deploy/api.yaml, line 6)",
    ]
    assert "image postgres 16.1 (compose.yaml, line 16): 19.0 is the newest" in printed
    assert "image python 3.12 (tests/Dockerfile, line 2): 3.14 is the newest" in printed


@pytest.mark.parametrize(
    "files",
    [
        # One file names the image, and the other one says how it is made.
        {
            "compose.yaml": "services:\n  app:\n    image: secret:1.0\n",
            "compose.override.yaml": "services:\n  app:\n    build: .\n",
        },
        # A block for several services.
        {
            "compose.yaml": """\
x-shop: &shop
  build:
    context: .
  image: secret:1.0
services:
  "a.b":
    <<: *shop
"""
        },
        {
            "compose.yaml": """\
services:
  a.b:
    image: 'secret:1.0'
    "build" : .
  c:
    image: python:3.12
"""
        },
        # The name can also stand there without a version.
        {
            "compose.yaml": "services:\n  app:\n    build: .\n    image: secret\n",
            "deploy.yaml": "spec:\n- image: secret:1.0\n",
        },
    ],
)
def test_a_service_can_say_in_many_ways_that_it_builds_an_image(
    part: Part, files: dict[str, str]
) -> None:
    given = part("repository").Files(files, lambda name: files[name].encode())
    found = {one.name: one.closed for one in part("images").find(given)}
    assert found.pop("secret") == WHY_BUILT
    assert set(found.values()) <= {""}


@pytest.mark.parametrize(
    "files",
    [
        # A job of a pipeline that is called so builds something else.
        {".gitlab-ci.yml": "image: python:3.12\nservices: []\nbuild:\n  script: x\n"},
        {"ci.yaml": "services:\n- redis:7.2\nimage: python:3.12\nbuild:\n  a: 1\n"},
        {"jobs.yaml": "jobs:\n  image: python:3.12\n  build: x\n"},
        # Another service does.
        {
            "compose.yaml": """\
services:
  a:
    build: .
  b:
    image: python:3.12
    command: |
      build: words
  c:
    build: c
  # Nobody wrote yet what this one is.
  d:
    image:
"""
        },
        # So does one with the same name in another folder.
        {
            "a/compose.yaml": "services:\n  app:\n    image: python:3.12\n",
            "b/compose.yaml": "services:\n  app:\n    build: .\n",
        },
        {"compose.yaml": "services:\n  app:\n    image: python:3.12\n    # build: .\n"},
    ],
)
def test_an_image_beside_something_else_is_asked_for(
    part: Part, files: dict[str, str]
) -> None:
    given = part("repository").Files(files, lambda name: files[name].encode())
    (pin,) = part("images").find(given)
    assert (pin.name, pin.version, pin.closed) == ("python", "3.12", "")


def _package(name: str, **needs: str) -> str:
    return json.dumps({"name": name, "dependencies": needs})


def test_a_node_package_of_the_repository_is_asked_for_nowhere(
    repository: Repository, sources: Sources, run: Run
) -> None:
    needs = {"@secret-shop/b": "^1.0.0", "react": "18.2.0"}
    repository.write(
        {
            "parts/a/package.json": _package("@secret-shop/a", **needs),
            "parts/b/package.json": _package("@secret-shop/b"),
            "parts/c/package.json": '{"name": ["secret"]}',
        }
    )
    sources.node("react", "18.2.0", "19.2.8", latest="19.2.8")
    printed = run("list")
    assert "secret" not in _said(sources)
    assert _own_parts(printed) == [
        "Node package @secret-shop/b 1.0.0 (parts/a/package.json, line 1)"
    ]
    assert "Node package react 18.2.0" in printed


def test_a_lock_file_of_npm_says_what_is_a_part_of_the_repository(
    repository: Repository, sources: Sources, run: Run
) -> None:
    npm = "https://registry.npmjs.org"
    packages = {
        "": {"workspaces": ["parts/*"]},
        "node_modules/@secret-shop/b": {"resolved": "parts/b", "link": True},
        "node_modules/secret-beside": {"resolved": "../beside", "link": True},
        "parts/b": {"name": "@secret-shop/b", "version": "1.0.0"},
        # The name of a folder that the project chose. The package has another one.
        "node_modules/secret-alias": {
            "name": "react",
            "version": "18.2.0",
            "resolved": f"{npm}/react/-/react-18.2.0.tgz",
        },
        # A part of the repository has this name too. The source says that it is public.
        "node_modules/preact": {
            "version": "10.0.0",
            "resolved": f"{npm}/preact/-/preact-10.0.0.tgz",
        },
        # Nothing says where these come from.
        "node_modules/secret-copy": {"version": "1.2.0"},
        "node_modules/vue": {"version": "3.5.0"},
    }
    needs = {
        "@secret-shop/b": "^1.0.0",
        "secret-beside": "^2.0.0",
        "secret-alias": "npm:react@^18.0.0",
        "preact": "^10.0.0",
        "secret-copy": "^1.0.0",
    }
    repository.write(
        {
            "package.json": _package("secret-shop", **needs),
            "package-lock.json": json.dumps({"packages": packages}),
            "parts/b/package.json": _package("@secret-shop/b"),
            "example/package.json": _package("preact"),
            "copy/package.json": _package("secret-copy"),
        }
    )
    sources.node("react", "18.2.0", "19.2.8", latest="19.2.8")
    sources.node("preact", "10.0.0", "10.1.0", latest="10.1.0")
    printed = run("list")
    said = _said(sources)
    assert "secret" not in said
    assert '"vue"' in said
    where = "(package.json, line 1"
    assert _own_parts(printed) == [
        f"secret-copy 1.2.0, Node package @secret-shop/b 1.0.0 {where}",
        f"Node package secret-beside 2.0.0 {where}",
        f"Node package secret-copy 1.2.0 {where})",
    ]
    assert f"Node package react 18.2.0 {where}): 19.2.8 is the newest" in printed
    assert f"Node package preact 10.0.0 {where}): 10.1.0 is the newest" in printed


def test_a_package_that_no_lock_file_holds_can_be_private(
    repository: Repository, sources: Sources, run: Run
) -> None:
    lock = {"packages": {"": {"name": "shop"}}}
    repository.write(
        {
            ".npmrc": "@secret:registry=https://packages.example.org/\n",
            "package.json": _package("shop", **{"@secret/new": "1.0.0"}),
            "package-lock.json": json.dumps(lock),
        }
    )
    assert "- it does not come from registry.npmjs.org: Node package @secret/new" in (
        run("list")
    )
    assert sources.asked == []


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("pyproject.toml", '[project]\nname = "Secret_Shop.b"\n'),
        ("pyproject.toml", '[tool.poetry]\nname = "secret-shop-b"\n'),
        ("setup.cfg", "[metadata]\nname = secret_shop_b\n"),
        ("setup.py", 'setup(name="secret-shop-b", version="1.0")\n'),
        ("setup.py", "setup(\n    name = 'Secret-Shop-B',\n)\n"),
    ],
)
def test_a_python_package_of_the_repository_is_asked_for_nowhere(
    repository: Repository, sources: Sources, run: Run, name: str, text: str
) -> None:
    needs = '["secret-shop-b>=1", "idna>=3"]'
    repository.write(
        {
            f"parts/b/{name}": text,
            "requirements.txt": "secret-shop-b==1.0\nidna==3.4\n",
            "parts/a/pyproject.toml": f"""\
[build-system]
requires = ["secret_shop_b"]

[project]
name = "secret-shop-a"
dependencies = {needs}
""",
            "parts/c/pyproject.toml": """\
[project]
name = "secret-shop-c"
dependencies = ["secret-shop-b==1.0"]
""",
        }
    )
    sources.package("idna", "3.4", "3.15")
    printed = run("list")
    assert "secret" not in _said(sources).casefold()
    assert _own_parts(printed) == ["secret-shop-b 1.0, secret-shop-b"]
    assert "- idna: 3.4 -> 3.15" in printed


def test_a_part_that_only_a_private_package_needs_is_asked_for_nowhere(
    repository: Repository, sources: Sources, run: Run
) -> None:
    beside = 'name = "secret-beside"\nsource = { editable = "../beside" }\n'
    lock = lock_file("idna 3.4", private=("secret-tool 1.0 secret-beside secret-b",))
    repository.write(
        {
            "pyproject.toml": """\
[project]
name = "shop"
dependencies = ["idna", "secret-tool"]
""",
            "uv.lock": f"{lock}\n[[package]]\n{beside}",
            "b/pyproject.toml": '[project]\nname = "secret-b"\n',
            # The lock file says that this one is public.
            "example/pyproject.toml": '[project]\nname = "idna"\n',
        }
    )
    sources.package("idna", "3.4", "3.15")
    assert "- idna: 3.4 -> 3.15" in run("list")
    assert "secret" not in _said(sources)
