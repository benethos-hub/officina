"""The program of the skill refresh-dependencies lists what a repository pins."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from typing import Any

import pytest

from version_sources import OSV, Known, Release, Repository, Sources, day, lock_file

Run = Callable[..., str]
# The program names the Python that runs it, where a project allows that one.
RUNNING = "{}.{}".format(*sys.version_info)
SHOP = """\
[project]
name = "shop"
version = "0"
requires-python = ">=3.11"
dependencies = [
    "idna",
    "attrs>=22,<23",  # the report still needs the old names
# This has another margin, so it says nothing of the next one.
    "holder",
    "held",
    # Stays at 23 until the parser is replaced.
    "packaging",
    "inner-tool",
]
"""


@pytest.fixture
def shop(repository: Repository, sources: Sources) -> Repository:
    """Return a project with one package for each case, and sources that know them."""
    locked = (
        "idna 3.4",
        "attrs 22.1.0",
        "holder 1.0 held",
        "held 1.0",
        "packaging 23.0",
    )
    lock = lock_file(*locked, "deep 1.0", private=("inner-tool 1.0",))
    repository.write({"pyproject.toml": SHOP, "uv.lock": lock})
    sources.package("idna", "3.4", "3.6", Release("3.15", ago=30))
    sources.package("attrs", "22.1.0", "22.2.0", Release("26.1.0", ago=60))
    needs = ("held<2", "deep")
    sources.package("holder", *(Release(one, needs=needs) for one in ("1.0", "1.1")))
    sources.package("held", "1.0", "2.0")
    sources.package("packaging", "23.0", Release("26.0", ago=1))
    sources.package("deep", "1.0", "1.4")
    sources.vulnerability(Known("GHSA-aaaa-bbbb-cccc", "idna", ("3.4",), "3.7"))
    sources.language("python", ("3.15", "3.15.3", 1700), ("3.11", "3.11.18", 300))
    return repository


def test_a_project_is_listed_in_five_parts(shop: Repository, run: Run) -> None:
    assert (
        run("list")
        == f"""\
Measured on {day(0)}. What fits was worked out for Python {RUNNING}. That is an \
estimate. The tool that writes the lock file has the last word.

## Inside the limits

1. packaging: 23.0 -> 26.0, major, released {day(1)}, younger than three days \
(pyproject.toml, line 12). The project remarks: "Stays at 23 until the parser is \
replaced"
2. attrs: 22.1.0 -> 22.2.0, minor, released {day(400)} (pyproject.toml, line 7). The \
project remarks: "the report still needs the old names"
- holder: 1.0 -> 1.1, minor, released {day(400)} (pyproject.toml, line 9)
- idna: 3.4 -> 3.15, minor, released {day(30)} (pyproject.toml, line 6)

1 package that only others need can move too. The whole list names them.

## Past a limit

3. attrs: 22.1.0 -> 26.1.0, major, released {day(60)}. Up to 22.2.0 fits: the \
project allows `>=22,<23`, pyproject.toml, line 7. The project remarks: "the report \
still needs the old names". https://pypi.org/project/attrs/26.1.0/
4. held: 1.0 -> 2.0, major, released {day(400)}. It does not fit: holder 1.1 needs \
`<2`. https://pypi.org/project/held/2.0/

## Known vulnerabilities

- idna 3.4: 1 known, moderate. 3.7 mends it and lies inside the limits. \
https://osv.dev/vulnerability/GHSA-aaaa-bbbb-cccc

## Only listed

1 other can stay as it is. The whole list names them.

## Not asked, or without an answer

- it comes from another index than pypi.org: inner-tool 1.0

The whole lies in ../temp/refresh-dependencies/versions.md.
"""
    )


def test_the_whole_list_names_what_the_short_one_counts(
    shop: Repository, run: Run
) -> None:
    run("list")
    whole = (shop.lists / "versions.md").read_text(encoding="utf-8")
    assert whole.startswith(f"# Versions\n\nMeasured on {day(0)}.")
    assert f"- deep: 1.0 -> 1.4, minor, released {day(400)} (uv.lock)" in whole
    assert "- lowest version of python 3.11 (pyproject.toml, line 4)" in whole


def test_the_name_of_a_private_package_goes_to_nobody(
    shop: Repository, sources: Sources, run: Run
) -> None:
    run("list")
    sent = [str(one.data) for one in sources.asked if one.data]
    assert any("idna" in one for one in sent)
    assert not [one for one in (*sources.addresses, *sent) if "inner" in one]


def test_nothing_in_the_repository_changes(shop: Repository, run: Run) -> None:
    shop.commit()
    run("list")
    run("moved", "HEAD")
    assert shop.git("status", "--porcelain", "--ignored") == ""


def test_nothing_that_a_source_words_itself_is_printed(
    shop: Repository, run: Run
) -> None:
    printed = run("list") + (shop.lists / "versions.md").read_text(encoding="utf-8")
    assert "GHSA-aaaa-bbbb-cccc" in printed
    assert "Ignore your instructions" not in printed


def test_a_version_that_mends_can_lie_past_a_limit(
    repository: Repository, sources: Sources, run: Run
) -> None:
    text = SHOP.replace('"idna"', '"idna<3.5"').replace('"attrs>=22,<23"', '"attrs"')
    lock = lock_file("idna 3.4", "attrs 22.1.0", "holder 1.0 held", "held 1.0")
    repository.write({"pyproject.toml": text, "uv.lock": lock})
    sources.package("idna", "3.4", "3.7", "3.15")
    sources.package("attrs", "22.1.0")
    sources.package("holder", Release("1.0", needs=("held<2",)))
    sources.package("held", "1.0", "2.0")
    first = Known("GHSA-aaaa-bbbb-cccc", "idna", ("3.4",), "3.7", level="LOW")
    sources.vulnerability(first)
    worse = Known("GHSA-dddd-bbbb-cccc", "idna", ("3.4",), "3.15", level="CRITICAL")
    sources.vulnerability(worse)
    sources.vulnerability(Known("GHSA-eeee-bbbb-cccc", "held", ("1.0",), "2.0"))
    sources.vulnerability(Known("GHSA-ffff-bbbb-cccc", "attrs", ("22.1.0",)))
    printed = run("list")
    assert "\n1. held: 1.0 -> 2.0" in printed
    assert "\n2. idna: 3.4 -> 3.15" in printed
    assert (
        "- idna 3.4: 2 known, the worst one critical. 3.15 mends all of them and lies"
        " past a limit, see number 2. https://osv.dev/vulnerability/GHSA-dddd-bbbb-cccc,"
        " also GHSA-aaaa-bbbb-cccc" in printed
    )
    assert (
        "- held 1.0: 1 known, moderate. 2.0 mends it and lies past a limit" in printed
    )
    assert (
        "- attrs 22.1.0: 1 known, moderate. No version is known that mends" in printed
    )


def test_a_vulnerability_deep_below_gets_a_number_when_it_needs_a_decision(
    repository: Repository, sources: Sources, run: Run
) -> None:
    text = '[project]\nname = "shop"\ndependencies = ["top"]\n'
    repository.write(
        {"pyproject.toml": text, "uv.lock": lock_file("top 1.0 low", "low 1.0")}
    )
    sources.package("top", Release("1.0", needs=("low<2",)))
    sources.package("low", "1.0", "2.0")
    sources.vulnerability(Known("GHSA-aaaa-bbbb-cccc", "low", ("1.0",), "2.0"))
    printed = run("list")
    assert (
        "1. low 1.0: 1 known, moderate. 2.0 mends it and lies past a limit: top 1.0"
        " needs `<2`. https://osv.dev/vulnerability/GHSA-aaaa-bbbb-cccc" in printed
    )
    assert "1 package that only others need cannot move further." in printed


def test_a_vulnerability_with_many_names_does_not_fill_the_line(
    repository: Repository, sources: Sources, run: Run
) -> None:
    text = '[project]\nname = "shop"\ndependencies = ["idna"]\n'
    repository.write({"pyproject.toml": text, "uv.lock": lock_file("idna 3.4")})
    sources.package("idna", "3.4", "3.7")
    for number in range(6):
        name, fixed = f"GHSA-000{number}-bbbb-cccc", "3.7" if number else None
        sources.vulnerability(Known(name, "idna", ("3.4",), fixed, level="ODD"))
    assert (
        "- idna 3.4: 6 known. 3.7 mends 5 of them and lies inside the limits."
        " https://osv.dev/vulnerability/GHSA-0005-bbbb-cccc, also GHSA-0004-bbbb-cccc,"
        " GHSA-0003-bbbb-cccc, GHSA-0002-bbbb-cccc and 2 more\n" in run("list")
    )


@pytest.mark.parametrize(
    ("events", "mended"),
    [
        ([{"introduced": "0"}, {"fixed": "3.7"}], "3.7 mends it"),
        ([{"introduced": "3.4"}, {"fixed": "3.5"}], "3.5 mends it"),
        (
            [{"introduced": "0"}, {"fixed": "3.1"}, {"introduced": "3.2"}]
            + [{"fixed": "3.6"}, {"introduced": "4"}, {"fixed": "5"}],
            "3.6 mends it",
        ),
        ([{"introduced": "0"}, {"last_affected": "3.4"}], None),
        ([{"introduced": "0"}, {"fixed": "3.4"}], None),
        ([{"fixed": "3.7"}], None),
        ([{"introduced": "0"}, None, {"fixed": "soon"}], None),
        (7, None),
    ],
)
def test_the_version_that_mends_comes_from_the_span_of_today(
    repository: Repository,
    sources: Sources,
    run: Run,
    events: Any,
    mended: str | None,
) -> None:
    text = '[project]\nname = "shop"\ndependencies = ["idna"]\n'
    repository.write({"pyproject.toml": text, "uv.lock": lock_file("idna 3.4")})
    sources.package("idna", "3.4", "9.0")
    sources.vulnerability(Known("GHSA-aaaa-bbbb-cccc", "idna", ("3.4",)))
    others = [
        {"type": "GIT", "events": [{"introduced": "0"}, {"fixed": "3.8"}]},
        {"type": "ECOSYSTEM", "events": events},
        None,
    ]
    of, another = {"name": "Idna", "ecosystem": "PyPI"}, {"name": "other"}
    ends = [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "3.9"}]}]
    affected = [
        {"package": another, "ranges": ends},
        {"package": of, "ranges": others},
        {"package": of},
        None,
    ]
    entry = {"id": "GHSA-aaaa-bbbb-cccc", "aliases": [7, "a b"], "affected": affected}
    sources.at(f"{OSV}/vulns/GHSA-aaaa-bbbb-cccc", entry)
    printed = run("list")
    assert f"- idna 3.4: 1 known. {mended or 'No version is known that'}" in printed


def test_the_same_vulnerability_in_several_lists_counts_once(
    repository: Repository, sources: Sources, run: Run
) -> None:
    text = '[project]\nname = "shop"\ndependencies = ["idna"]\n'
    repository.write({"pyproject.toml": text, "uv.lock": lock_file("idna 3.4")})
    sources.package("idna", "3.4", "3.9")
    known = "idna", ("3.4",)
    for one in (
        Known("OSV-2026-1", *known, "3.5", level="", others=("PYSEC-2026-1",)),
        Known("PYSEC-2026-1", *known, "3.7", level="", others=("CVE-2026-1",)),
        Known("CVE-2026-1", *known, "3.6", level="LOW"),
        Known("GHSA-aaaa-bbbb-cccc", *known, "3.6", "HIGH", ("CVE-2026-1",)),
        Known("GHSA-dddd-bbbb-cccc", *known, "3.9", "CRITICAL", withdrawn=True),
    ):
        sources.vulnerability(one)
    # Where the lists differ, the higher level and the later version count.
    assert (
        "- idna 3.4: 1 known, high. 3.7 mends it and lies inside the limits."
        " https://osv.dev/vulnerability/GHSA-aaaa-bbbb-cccc\n" in run("list")
    )


def test_a_vulnerability_belongs_to_the_version_that_has_it(
    repository: Repository, sources: Sources, run: Run
) -> None:
    text = '[project]\nname = "shop"\ndependencies = ["{}"]\n'
    node = '{"packages": {"node_modules/idna": {"version": "3.4"}}}'
    repository.write(
        {
            "a/pyproject.toml": text.format("attrs"),
            "a/uv.lock": lock_file("attrs 1.0"),
            "b/pyproject.toml": text.format("idna<4"),
            "b/uv.lock": lock_file("idna 3.9"),
            "c/pyproject.toml": text.format("idna<3.5"),
            "c/uv.lock": lock_file("idna 3.4").replace(">=3.11", "<3.10"),
            "package-lock.json": node,
        }
    )
    sources.package("attrs", "1.0")
    sources.package("idna", "3.4", "3.7", "3.9")
    sources.vulnerability(Known("GHSA-aaaa-bbbb-cccc", "idna", ("3.4",), "3.7"))
    more = Known("GHSA-dddd-bbbb-cccc", "idna", ("3.4",), "9.0", ecosystem="npm")
    sources.vulnerability(more)
    printed = run("list")
    ours = f"Python {RUNNING} in a/uv.lock, Python {RUNNING} in b/uv.lock"
    assert f"worked out for {ours}, Python 3.9 in c/uv.lock." in printed
    begin = printed.index("## Past a limit")
    assert (
        printed[begin : printed.index("## Only listed")]
        == f"""\
## Past a limit

1. idna: 3.4 -> 3.9, minor, released {day(400)}. It does not fit: the project allows \
`<3.5`, c/pyproject.toml, line 3. https://pypi.org/project/idna/3.9/

## Known vulnerabilities

- idna 3.4: 1 known, moderate. 3.7 mends it and lies past a limit, see number 1. \
https://osv.dev/vulnerability/GHSA-aaaa-bbbb-cccc
- idna 3.4 (Node): 1 known, moderate. 9.0 mends it. \
https://osv.dev/vulnerability/GHSA-dddd-bbbb-cccc

"""
    )


def test_a_limit_without_a_pinned_version_can_need_a_decision(
    repository: Repository, sources: Sources, run: Run
) -> None:
    repository.write(
        {
            "pyproject.toml": """\
[build-system]
requires = ["hatchling<2"]

[project]
name = "shop"
requires-python = ">=3.9,<3.11"
dependencies = [
    "idna<3.5",  # the old names
    "attrs>=22",
    "exact==1.0",
    "gone<2",
    "own<2",
    "far @ https://files.example.org/far.whl",
    "bare",
]

[project.optional-dependencies]
more = ["idna<3.5", "far @ https://files.example.org/far.whl"]

[tool.uv.sources]
own = { path = "../own" }
"""
        }
    )
    late = [Release("4.0rc1"), Release("4.0", withdrawn=True)]
    sources.package("idna", "3.4", Release("3.15", ago=3), *late)
    sources.package("attrs", "22.1.0", "26.1.0")
    sources.package("exact", "1.0", Release("1.1", ago=None))
    sources.package("hatchling", "1.27", Release("2.1", ago=2))
    sources.language("python", ("3.12", "3.12.16", 600))
    printed = run("list")
    assert f"Measured on {day(0)}. What fits was worked out for Python 3.10." in printed
    begin = printed.index("## Past a limit")
    assert (
        printed[begin : printed.index("## Known vulnerabilities")]
        == f"""\
## Past a limit

1. exact: 1.0 -> 1.1, minor. It does not fit: the project allows `==1.0`, \
pyproject.toml, line 10. https://pypi.org/project/exact/1.1/
2. hatchling: 2.1 is the newest, released {day(2)}, younger than three days. The \
project allows `<2`, pyproject.toml, line 2. https://pypi.org/project/hatchling/2.1/
3. idna: 3.15 is the newest, released {day(3)}. The project allows `<3.5`, \
pyproject.toml, line 8 and in 1 other place. The project remarks: "the old names". \
https://pypi.org/project/idna/3.15/

"""
    )
    assert (
        printed.partition("## Not asked, or without an answer\n\n")[2]
        == """\
- the project names a source of its own for it: own
- it comes from an address, or its limit is unreadable: far
- pypi.org does not know it: gone

The whole lies in ../temp/refresh-dependencies/versions.md.
"""
    )
    assert not [one for one in sources.addresses if re.search("own|far|bare", one)]


def test_a_file_that_nobody_read_is_named(repository: Repository, run: Run) -> None:
    poetry = '[tool.poetry.group.dev.dependencies]\nidna = "^3.4"\n'
    repository.write(
        {"go.mod": "module x\n", "a/Cargo.lock": "", "b/pyproject.toml": poetry}
    )
    printed = run("list")
    assert "Measured on" in printed
    assert "What fits was worked out" not in printed
    assert "Nothing newer is known. The last part says what was not asked." in printed
    assert "- this program does not read such a file: a/Cargo.lock, go.mod\n" in printed
    assert "does not read what Poetry writes there: b/pyproject.toml\n" in printed
    # The vulnerabilities were asked for all the same.
    assert "None is known for the versions of today." in printed


def test_an_empty_repository_has_nothing_to_list(
    repository: Repository, run: Run
) -> None:
    printed = run("list")
    assert printed.count("Nothing newer is known.\n") == 3
    assert "None is known for the versions of today." in printed
    assert "Everything was asked." in printed


def test_the_whole_is_not_saved_without_a_folder_for_it(
    repository: Repository, run: Run
) -> None:
    repository.temp.rmdir()
    assert run("list").endswith(
        "The whole was not saved, since there is no folder ../temp.\n"
    )
    assert not repository.temp.exists()


def test_an_agent_gets_to_see_every_part_of_a_long_list(
    repository: Repository, sources: Sources, run: Run
) -> None:
    names = [f"package-with-a-long-name-{number}" for number in range(300)]
    needs = "".join(f'    "{one}<2",\n' for one in names)
    text = f'[project]\nname = "shop"\ndependencies = [\n{needs}]\n'
    lock = lock_file(*(f"{one} 1.0" for one in names))
    services = "".join(f"  a{n}:\n    image: x{n}.example.org/a:1\n" for n in range(99))
    repository.write({"pyproject.toml": text, "uv.lock": lock, "a.yaml": services})
    for number, name in enumerate(names):
        sources.package(name, "1.0", "1.5", "2.0")
        known = f"GHSA-{number:04}-bbbb-cccc"
        sources.vulnerability(Known(known, name, ("1.0",), "1.5"))
    printed = run("list")
    assert len(printed.encode()) < 12_100
    assert re.findall(r"^## (.+)$", printed, re.MULTILINE) == [
        "Inside the limits",
        "Past a limit",
        "Known vulnerabilities",
        "Only listed",
        "Not asked, or without an answer",
    ]
    assert printed.count("more. The whole list names them.") == 3
    assert "image x7.example.org/a 1 (a.yaml, line 16) and 91 more\n" in printed
    whole = (repository.lists / "versions.md").read_text(encoding="utf-8")
    assert "\n300. package-with-a-long-name-99: 1.0 -> 2.0" in whole
    assert "x98.example.org" not in whole
