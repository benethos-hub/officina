"""The program that lists versions says what moved since a commit."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from version_sources import Repository, Sources, checksum, commit, lock_file

Run = Callable[..., str]
Part = Callable[[str], Any]
SHOP = '[project]\nname = "shop"\ndependencies = ["idna", "attrs>=22,<23", "old<2"]\n'


def _table(printed: str) -> list[str]:
    return [one for one in printed.splitlines() if one.startswith("| ")]


def test_what_moved_stands_in_a_table(
    repository: Repository, sources: Sources, run: Run
) -> None:
    before = lock_file("idna 3.4", "attrs 22.1.0 deep", "old 1.0", "deep 1.0")
    repository.write({"pyproject.toml": SHOP, "uv.lock": before})
    repository.write({"Dockerfile": f"FROM python:3.12@{checksum('a')}\n"})
    first = repository.commit()
    after = lock_file("idna 3.15", "attrs 26.1.0 deep", "new 2.0", "deep 1.1")
    text = SHOP.replace(">=22,<23", ">=22").replace('"old<2"', '"new>=2"')
    repository.write({"pyproject.toml": text, "uv.lock": after})
    repository.write({"Dockerfile": f"FROM python:3.12@{checksum('b')}\n"})
    assert (
        run("moved", first[:10])
        == f"""\
What moved since {first[:10]}: 1 major, 2 minor, 1 built anew, 1 changed, 1 new, 1 gone.

## Named by the repository itself

| What | Old | New | Step | File |
|---|---|---|---|---|
| attrs | 22.1.0 | 26.1.0 | major | uv.lock |
| idna | 3.4 | 3.15 | minor | uv.lock |
| image python | 3.12 | 3.12 | built anew | Dockerfile |
| limit of attrs | `>=22,<23` | `>=22` | changed | pyproject.toml |
| new | - | 2.0 | new | uv.lock |
| old | 1.0 | - | gone | uv.lock |

## Needed by other packages alone

| What | Old | New | Step | File |
|---|---|---|---|---|
| deep | 1.0 | 1.1 | minor | uv.lock |

The whole lies in ../temp/refresh-dependencies/moved.md.
"""
    )
    whole = (repository.lists / "moved.md").read_text(encoding="utf-8")
    assert whole.startswith(f"# What moved\n\nWhat moved since {first[:10]}: ")
    # The files count as they lie there, with a commit or without one.
    assert _table(run("moved", first)) == _table(whole)
    assert repository.commit()
    assert _table(run("moved", first)) == _table(whole)
    assert run("moved", "HEAD").startswith("Nothing that is pinned moved since HEAD.\n")
    assert sources.asked == []


def test_the_same_step_in_several_files_is_one_row(
    repository: Repository, run: Run
) -> None:
    names = [f".github/workflows/{one}.yml" for one in "abc"]
    text = "steps:\n  - uses: acme/x@v4\n  - uses: acme/y@{}\n"
    repository.write({one: text.format(commit("a")) for one in names})
    first = repository.commit()
    new = text.replace("x@v4", "x@v7").format(commit("b"))
    repository.write({one: new for one in names})
    assert _table(run("moved", first))[1:] == [
        "| action acme/x | v4 | v7 | major | .github/workflows/a.yml,"
        " .github/workflows/b.yml and 1 more |",
        f"| action acme/y | {commit('a')[:19]} | {commit('b')[:19]} | built anew |"
        " .github/workflows/a.yml, .github/workflows/b.yml and 1 more |",
    ]


def test_everything_that_is_listed_can_move(repository: Repository, run: Run) -> None:
    def node(version: str) -> str:
        packages = {
            "": {},
            "node_modules/react": {"version": version},
            "node_modules/a/node_modules/deep": {"version": "1.0.0"},
            "node_modules/deep": {"version": version},
        }
        return json.dumps({"packages": packages})

    images = "app:\n  image: x:{version}-slim\npage:\n  image: y:1.0\n"

    def write(version: str) -> None:
        repository.write(
            {
                "package-lock.json": node(version),
                "package.json": f'{{"dependencies": {{"react": "^{version}"}}}}',
                ".python-version": f"{version}\n",
                "compose.yaml": images.format(version=version),
                "requirements.txt": f"idna=={version}\nattrs>={version}\n",
                "a/pyproject.toml": f'[project]\ndependencies = ["x=={version}"]\n',
            }
        )

    write("1.2.3")
    first = repository.commit()
    write("1.3.0")
    head = "| What | Old | New | Step | File |"
    react = "limit of Node package react"
    deep = "| Node package deep | 1.0.0, 1.2.3 | 1.0.0, 1.3.0 | minor |"
    assert _table(run("moved", first)) == [
        head,
        "| idna | 1.2.3 | 1.3.0 | minor | requirements.txt |",
        "| image x | 1.2.3-slim | 1.3.0-slim | minor | compose.yaml |",
        "| language python | 1.2.3 | 1.3.0 | minor | .python-version |",
        "| Node package react | 1.2.3 | 1.3.0 | minor | package-lock.json |",
        "| x | 1.2.3 | 1.3.0 | minor | a/pyproject.toml |",
        "| limit of attrs | `>=1.2.3` | `>=1.3.0` | changed | requirements.txt |",
        f"| {react} | `^1.2.3` | `^1.3.0` | changed | package.json |",
        head,
        f"{deep} package-lock.json |",
    ]


def test_a_limit_that_goes_is_seen(repository: Repository, run: Run) -> None:
    lock = lock_file("idna 3.4", "attrs 22.1.0", "old 1.0")
    repository.write({"pyproject.toml": SHOP, "uv.lock": lock})
    first = repository.commit()
    repository.write({"pyproject.toml": SHOP.replace(">=22,<23", "")})
    row = "| limit of attrs | `>=22,<23` | - | gone | pyproject.toml |"
    assert _table(run("moved", first))[1:] == [row]
    repository.write({"pyproject.toml": SHOP.replace('"idna"', '"idna>=3"')})
    row = "| limit of idna | - | `>=3` | new | pyproject.toml |"
    assert _table(run("moved", first))[1:] == [row]


def test_a_repository_without_a_commit_says_so(
    repository: Repository, run: Run
) -> None:
    repository.write({"requirements.txt": "idna==3.4\n"})
    assert run("moved", "HEAD", code=1) == "The repository has no commit 'HEAD'.\n"
    repository.commit()
    for name in ("nosuch", "--output=x", "HEAD:requirements.txt", "HEAD^{tree}", ""):
        printed = run("moved", "--", name, code=1)
        assert printed == f"The repository has no commit {name!r}.\n"
    assert run("moved", "main").startswith("Nothing that is pinned moved")


def test_a_folder_without_a_repository_says_so(
    repository: Repository, run: Run
) -> None:
    (repository.top / ".git").rename(repository.temp / "git")
    assert run("list", code=1) == "This folder belongs to no repository.\n"


def test_a_link_and_a_repository_inside_are_left_out(
    repository: Repository, run: Run
) -> None:
    repository.write({"Dockerfile": "FROM a:1.0\n", "elsewhere": "FROM b:1.0\n"})
    content = repository.git("hash-object", "-w", "elsewhere").strip()
    for kind, name in (("120000", "Containerfile"), ("160000", "a.dockerfile")):
        entry = f"{kind},{content if kind == '120000' else commit('a')},{name}"
        repository.git("update-index", "--add", "--cacheinfo", entry)
    author = ("-c", "user.name=Trial", "-c", "user.email=trial@example.org")
    repository.git("add", "Dockerfile")
    repository.git(*author, "commit", "--quiet", "--message=Work")
    repository.write({"Dockerfile": "FROM a:2.0\n"})
    row = "| image a | 1.0 | 2.0 | major | Dockerfile |"
    assert _table(run("moved", "HEAD"))[1:] == [row]


def test_a_link_that_no_commit_holds_is_left_out_too(
    repository: Repository, run: Run
) -> None:
    first = repository.commit()
    (repository.temp / "Dockerfile").write_text("FROM a:1.0\n", encoding="utf-8")
    try:
        (repository.top / "Dockerfile").symlink_to(repository.temp / "Dockerfile")
    except OSError:
        pytest.skip("this system lets the user create no links")
    assert run("moved", first).startswith("Nothing that is pinned moved since")


def test_a_file_that_is_too_large_is_left_out(
    repository: Repository, part: Part, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(part("repository"), "_MOST_BYTES", 1000)
    long = "FROM b:1.0\n" + "#" * 1000
    repository.write({"b.dockerfile": long, "c.dockerfile": "FROM c:1.0\n"})
    first = repository.commit()
    repository.write({"b.dockerfile": long.replace("1.0", "2.0")})
    repository.write({"c.dockerfile": "FROM c:2.0\n"})
    row = "| image c | 1.0 | 2.0 | major | c.dockerfile |"
    assert _table(run("moved", first))[1:] == [row]


def test_a_long_table_is_cut_and_stands_whole_in_the_file(
    repository: Repository, run: Run
) -> None:
    names = [f"package-{number:03}" for number in range(400)]
    needs = ", ".join(f'"{one}"' for one in names[:200])
    text = f'[project]\nname = "shop"\ndependencies = [{needs}]\n'
    lock = lock_file(*(f"{one} 1.0" for one in names))
    repository.write({"pyproject.toml": text, "uv.lock": lock})
    first = repository.commit()
    lock = lock_file(*(f"{one} 1.1" for one in names))
    repository.write({"uv.lock": lock})
    printed = run("moved", first)
    assert len(printed.encode()) < 12_100
    assert "What moved since" in printed and ": 400 minor.\n" in printed
    assert printed.count("140 more rows stand in the whole table.") == 2
    whole = (repository.lists / "moved.md").read_text(encoding="utf-8")
    assert len(_table(whole)) == 402


def test_what_a_file_writes_cannot_break_the_table(
    repository: Repository, run: Run
) -> None:
    repository.write(
        {"Dockerfile": "FROM a|b\u200b:1.0\nFROM long" + "g" * 300 + ":1\n"}
    )
    first = repository.commit()
    repository.write(
        {"Dockerfile": "FROM a|b\u200b:2.0\nFROM long" + "g" * 300 + ":2\n"}
    )
    a, long = _table(run("moved", first))[1:]
    assert a == "| image a\\|b | 1.0 | 2.0 | major | Dockerfile |"
    assert long.startswith("| image longg") and "...` " not in long
    assert len(long) < 160


@pytest.mark.parametrize(
    ("old", "new", "step"),
    [
        ("1.9", "2.0", "major"),
        ("1.9", "1.10", "minor"),
        ("1.9.1", "1.9.2", "patch"),
        ("1.9", "1.9.1", "patch"),
        ("2", "2.0.1", "patch"),
        ("1.9.0.1", "1.9.0.2", "patch"),
        ("2.0", "1.9", "older"),
        ("2.0rc1", "2.0", "patch"),
        ("2.0", "2.0rc1", "older"),
        ("2025.7.1", "2026.1.1", "by date"),
        ("9.0", "2026.1", "major"),
        ("2026.1", "1!1.0", "major"),
        ("1!1.0", "2026.1", "older"),
        ("v1.2-slim", "v2.0-slim", "major"),
        ("main", "v1", "changed"),
    ],
)
def test_the_kind_of_a_step(part: Part, old: str, new: str, step: str) -> None:
    assert part("moved")._step(old, new) == step
