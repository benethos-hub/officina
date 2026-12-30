"""The program that lists versions reads Python projects and works out what fits."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from itertools import product
from typing import Any

import pytest
from packaging.markers import Marker
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

from version_sources import Release, Sources, day, lock_file, moment

Part = Callable[[str], Any]
Fits = Callable[..., dict[str, Any]]
NOW = datetime.now(UTC)
VERSIONS = """
0 0.1 0.9.0 1 1.0 1.0.0 1.0.1 1.1 1.1.dev1 1.1a1 1.1a1.dev2 1.1a2 1.1b1 1.1rc1
1.1rc1.post1 1.1.post1 1.1.post1.dev3 1.1.post2.dev0 1.1.post2 1.1+local 1.1+local.7
1.1+7 1.2 1.9 1.10 1.10.0.1 2 2.0 2.0.0rc1 2.0.dev0 2.0.dev1 2.1.3 3.0 10.2 2024.1
2024.10.1 1!0.5 1!1.0 1!1.0rc1
""".split()
RANGES = """
>=1 >1 <2 <=2 ==1.1 ==1.1.* !=1.1 !=1.1.* ~=1.1 ~=1.1.0 ~=1.1.post1 >=1.1,<2 >1.1 <1.1
<1.1rc1 >1.1rc1 <=1.1 >=1.1rc1 ==1.1+local !=1.1+local ===1.1 >=1!0.5 <1!1 ==1!1.*
>1.1.post1 <1.1.post1 >=2.0.dev0 <2.0.dev0 >2.0.dev0 ~=2024.1 ==1 ==1.0.0 ==2.*
>=1,!=1.1,<1.9
""".split()


def test_versions_are_ordered_as_the_rules_of_python_say(part: Part) -> None:
    read = part("python_versions").Version.read
    for one, other in product(VERSIONS, repeat=2):
        assert (read(one) < read(other)) is (Version(one) < Version(other)), one + other
        assert (read(one) == read(other)) is (Version(one) == Version(other))
    assert [str(read(one)) for one in VERSIONS] == [
        str(Version(one)) for one in VERSIONS
    ]


def test_ranges_allow_what_the_rules_of_python_allow(part: Part) -> None:
    versions = part("python_versions")
    for text, one in product(RANGES, VERSIONS):
        theirs = SpecifierSet(text).contains(one, prereleases=True)
        mine = versions.Range.read(text).allows(versions.Version.read(one))
        assert mine is theirs, f"{one} in {text}"


@pytest.mark.parametrize(
    ("given", "normal"),
    [("v1.0", "1.0"), ("1.0-1", "1.0.post1"), ("1.0.RC.1", "1.0rc1"), ("1_0", None)]
    + [("1.0dev", "1.0.dev0"), ("1.0.post", "1.0.post0"), ("1.0-alpha", "1.0a0")]
    + [
        (one, None) for one in ("", "latest", "1..0", "1.0 x", "1.0\n2", "9" * 500, "١")
    ],
)
def test_only_what_looks_like_a_version_is_one(
    part: Part, given: str, normal: str | None
) -> None:
    version = part("python_versions").Version.read(given)
    assert (None if version is None else str(version)) == normal


@pytest.mark.parametrize("text", ["=>1", "1.0", ">=", ">=x", "~=1", "<2 or >3", "^1.0"])
def test_a_range_that_nobody_understands_is_none(part: Part, text: str) -> None:
    assert part("python_versions").Range.read(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "idna",
        "Idna_x.Y>=3,<4",
        "idna (>=3,<4)",
        "idna [a, B_c] >= 3 ; python_version < '3.9' and extra == 'x'",
        "idna;os_name=='nt'",
        "idna @ https://files.example.org/idna.whl ; os_name == 'nt'",
        "idna[a] @ https://files.example.org/idna.whl",
    ],
)
def test_a_requirement_is_read_in_all_its_forms(part: Part, text: str) -> None:
    mine, theirs = part("python_versions").Requirement.read(text), Requirement(text)
    assert mine.name == canonicalize_name(theirs.name)
    assert mine.extras == {canonicalize_name(one) for one in theirs.extras}
    assert (mine.range is None) is (theirs.url is not None)
    assert SpecifierSet(str(mine.range or "")) == theirs.specifier
    assert bool(mine.condition) is (theirs.marker is not None)


@pytest.mark.parametrize("text", ["", "*", "-r more.txt", "ä==1", "_a", "[x]>=1"])
def test_a_text_that_names_no_package_is_no_requirement(part: Part, text: str) -> None:
    assert part("python_versions").Requirement.read(text) is None


CONDITIONS = [
    "python_version >= '3.10'",
    "python_version < '3.10'",
    "python_full_version < '3.15.2'",
    "python_version in '3.14 3.15'",
    "sys_platform == 'linux'",
    "sys_platform == 'win32'",
    "sys_platform != 'win32' and python_version < '3.16'",
    "sys_platform == 'win32' and python_version < '3.15'",
    "extra == 'socks'",
    "extra == 'other' or python_version >= '3.15'",
    "(extra == 'other' or os_name == 'nt') and python_version >= '3.15'",
    "(extra == 'other' or python_version < '3') and os_name == 'nt'",
    "platform_system == 'Linux' and implementation_name == 'cpython'",
    "platform_python_implementation == 'PyPy'",
    # The version can stand on the left side.
    "'3.15' <= python_version",
    "'3.15' < python_version",
    "'3.15' >= python_version",
    "'3.15' > python_version",
    "'3.15' == python_version",
    "'socks' == extra",
    "python_version not in '3.14 3.15'",
]


@pytest.mark.parametrize("condition", CONDITIONS)
def test_a_condition_may_hold_when_it_does_on_one_platform(
    part: Part, condition: str
) -> None:
    versions = part("python_versions")
    given = {"python_version": "3.15", "python_full_version": "3.15.3"}
    platforms = [
        {"sys_platform": one, "os_name": name, "platform_system": system}
        | {"implementation_name": of, "platform_python_implementation": kind}
        for one, name, system in (
            ("linux", "posix", "Linux"),
            ("win32", "nt", "Windows"),
        )
        for of, kind in (("cpython", "CPython"), ("pypy", "PyPy"))
    ]
    theirs = any(
        Marker(condition).evaluate(given | platform | {"extra": extra})
        for platform, extra in product(platforms, ("", "socks"))
    )
    python = versions.Version((3, 15, 3))
    assert versions.may_hold(condition, python, {"socks"}) is theirs


@pytest.mark.parametrize(
    "condition",
    [
        "",
        "a b c",
        "python_version ~ 3",
        # What a platform calls its release need not be a version.
        "platform_release >= '5.0'",
        "python_version < '3' x",
        "(python_version < '3'",
        "(" * 9999,
        "x" * 9999,
    ],
)
def test_a_condition_that_nobody_understands_may_hold(
    part: Part, condition: str
) -> None:
    versions = part("python_versions")
    assert versions.may_hold(condition, versions.Version((3, 15)), ()) is True


@pytest.fixture
def projects(part: Part) -> Callable[..., list[Any]]:
    """Return a function that reads the projects of some files."""

    def read(files: Mapping[str, str]) -> list[Any]:
        there = part("repository").Files(files, lambda name: files[name].encode())
        found = part("python_projects").python_projects(there, NOW)
        return list(found)

    return read


@pytest.fixture
def fits(part: Part, projects: Any, sources: Sources) -> Fits:
    """Return a function that says what becomes of the packages of a project."""

    def fits(files: Mapping[str, str], python: tuple[int, ...] = (3, 15, 3)) -> Any:
        (project,) = projects(files)
        index = part("python_index").PythonIndex(part("asking").Asking(sources))
        version = part("python_versions").Version(python)
        found = part("fitting").Fitting(project, index, version).fits()
        return {
            name: (
                one.fits and str(one.fits.version),
                one.newest and str(one.newest.version),
                "; ".join(one.held_by),
            )
            for name, one in found.items()
        }

    return fits


def _shop(*needs: str, lock: str, more: str = "") -> dict[str, str]:
    """Return the files of a project that needs something."""
    listed = "".join(f'  "{one}",\n' for one in needs)
    text = f'[project]\nname = "shop"\ndependencies = [\n{listed}]\n{more}'
    return {"pyproject.toml": text, "uv.lock": lock}


def test_a_package_goes_back_when_it_needs_too_much_of_another(
    fits: Fits, sources: Sources
) -> None:
    sources.package(
        "web", *(Release(f"1.{n}", needs=(f"model>={n // 3}",)) for n in range(1, 30))
    )
    sources.package("model", *(f"{number}.0" for number in range(1, 10)))
    lock = lock_file("web 1.5 model", "model 2.0")
    assert fits(_shop("web", "model<5", lock=lock)) == {
        "web": (
            "1.14",
            "1.29",
            "web 1.15 needs `model>=5`, and the project allows `<5`,"
            " pyproject.toml, line 5",
        ),
        "model": ("4.0", "9.0", "the project allows `<5`, pyproject.toml, line 5"),
    }
    # Only the versions that matter were asked for, and not each of them.
    asked = [one for one in sources.addresses if "/pypi/web/" in one]
    assert len(asked) < 10


def test_two_packages_that_contradict_each_other_go_as_far_as_both_can(
    fits: Fits, sources: Sources
) -> None:
    sources.package(
        "client",
        *(Release(f"{n}.0", needs=(f"core=={n}.0",)) for n in range(1, 13)),
    )
    sources.package(
        "driver",
        *(Release(f"{n}.0", needs=(f"core=={n}.0",)) for n in range(1, 6)),
    )
    sources.package("core", *(f"{number}.0" for number in range(1, 13)))
    lock = lock_file("client 2.0 core", "driver 2.0 core", "core 2.0")
    # What the project allows is not what stands in the way.
    found = fits(_shop("client", "driver", "core>=1", lock=lock))
    assert {name: one[0] for name, one in found.items()} == {
        "client": "5.0",
        "driver": "5.0",
        "core": "5.0",
    }
    assert found["driver"][1] is None
    assert found["client"][1:] == (
        "12.0",
        "client 6.0 needs `core==6.0`, and driver 5.0 needs `==5.0`",
    )


def test_a_package_stays_when_the_next_one_goes_no_further(
    fits: Fits, sources: Sources
) -> None:
    sources.package("web", "1.0", Release("2.0", needs=("model>=2",)))
    sources.package("model", "1.0", Release("2.0", needs=("core>=3",)))
    sources.package("core", "1.0", "2.0", "3.0")
    lock = lock_file("web 1.0 model", "model 1.0 core", "core 1.0")
    assert fits(_shop("web", "model", "core<3", lock=lock)) == {
        "web": (
            None,
            "2.0",
            "web 2.0 needs `model>=2`, and model goes no further than 1.0",
        ),
        "model": (
            None,
            "2.0",
            "model 2.0 needs `core>=3`, and the project allows `<3`,"
            " pyproject.toml, line 6",
        ),
        "core": ("2.0", "3.0", "the project allows `<3`, pyproject.toml, line 6"),
    }


def test_what_a_new_version_needs_for_the_first_time_counts_too(
    fits: Fits, sources: Sources
) -> None:
    sources.package("web", "1.0", Release("2.0", needs=("fresh", "low>=1")))
    sources.package("fresh", Release("1.0", needs=("low<2",)))
    sources.package("low", "1.0", "1.5", "2.0")
    lock = lock_file("web 1.0", "low 1.0")
    found = fits(_shop("web", "low", lock=lock))
    assert found["web"][0] == "2.0"
    assert found["low"] == ("1.5", "2.0", "fresh 1.0 needs `<2`")


@pytest.mark.parametrize(
    ("page", "last"), [("web", [None, "2.0"]), ("web[new]", [None, None])]
)
def test_a_need_counts_for_its_extra_and_its_python_alone(
    fits: Fits, sources: Sources, page: str, last: list[str | None]
) -> None:
    needs = (
        "low<2; extra == 'old'",
        "other<2; extra == 'new'",
        "third<2; python_version < '3.10'",
    )
    sources.package("web", Release("1.0", needs=needs))
    # Another package can want an extra that the project does not name.
    sources.package("page", Release("1.0", needs=(page,)))
    names = ("low", "other", "third", "own")
    for name in names:
        sources.package(name, "1.0", "2.0")
    lock = lock_file("web 1.0 low", "page 1.0 web", *(f"{one} 1.0" for one in names))
    own = "own<2; python_version < '3.10'"
    found = fits(_shop("web[old]", "page", "low", "other", "third", own, lock=lock))
    assert [found[one][0] for one in names] == [*last, "2.0", "2.0"]


def test_releases_that_are_not_meant_for_all_are_left_out(
    fits: Fits, sources: Sources
) -> None:
    more = [Release("1.2", withdrawn=True), Release("2.0rc1")]
    sources.package("a", "1.0", "1.1", *more)
    sources.package("b", "1.0", *more)
    sources.package("c", "1.0", Release("1.1", python=">=3.16"), "0.9")
    lock = lock_file("a 1.0", "b 1.0", "c 1.0")
    assert fits(_shop("a", "b>=1.0rc1", "c", lock=lock)) == {
        "a": ("1.1", None, ""),
        "b": ("2.0rc1", None, ""),
        "c": (None, "1.1", "it needs Python `>=3.16`"),
    }


def test_the_newest_python_of_a_project_counts(fits: Fits, sources: Sources) -> None:
    releases = [Release("1.1", python="<3.13"), Release("1.2", python=">=3.14")]
    sources.package("a", "1.0", *releases)
    lock = lock_file("a 1.0")
    assert fits(_shop("a", lock=lock))["a"][0] == "1.2"
    older = lock.replace(">=3.12", ">=3.10,<3.13")
    assert fits(_shop("a", lock=older))["a"][:2] == ("1.1", "1.2")


def test_a_limit_that_leaves_out_the_version_of_today_is_named(
    fits: Fits, sources: Sources
) -> None:
    # Somebody changed the limit, and the lock file is older.
    sources.package("a", "3.4", "3.9")
    sources.package("b", "1.0", Release("2.0", needs=("nosuch",)))
    found = fits(_shop("a<3", "b", lock=lock_file("a 3.4", "b 1.0")))
    assert found == {
        "a": (None, "3.9", "the project allows `<3`, pyproject.toml, line 4"),
        # Nobody can install what the index does not know.
        "b": (None, "2.0", "b 2.0 needs `nosuch`"),
    }


def test_an_override_comes_before_every_other_limit(
    fits: Fits, sources: Sources
) -> None:
    sources.package("web", Release("1.0", needs=("low<2",)))
    sources.package("low", "1.0", "2.0", "3.0")
    lock = lock_file("web 1.0 low", "low 1.0")
    more = '[tool.uv]\noverride-dependencies = ["low<3"]\n'
    found = fits(_shop("web", "low<1.5", lock=lock, more=more))
    assert found["low"][:2] == ("2.0", "3.0")


@pytest.mark.parametrize(
    "given",
    ['"{}T00:00:00Z"', "{}T00:00:00Z", "{}T00:00:00", '"{}"', '"{}T02:00:00+02:00"'],
)
def test_a_project_can_name_the_day_up_to_which_releases_count(
    fits: Fits, sources: Sources, given: str
) -> None:
    sources.package("a", "1.0", Release("1.1", ago=40), Release("1.2", ago=20))
    options = f"\n[options]\nexclude-newer = {given.format(day(30))}\n"
    lock = lock_file("a 1.0").replace("\n\n[[package]]", f"\n{options}\n[[package]]", 1)
    files = _shop("a", lock=lock) | {"uv.toml": "exclude-newer = 'as in the lock'\n"}
    assert fits(files)["a"] == (
        "1.1",
        "1.2",
        f"the project leaves out what came after {day(30)}",
    )


def test_a_project_can_leave_out_young_releases(fits: Fits, sources: Sources) -> None:
    for name in ("a", "b", "c"):
        old, young = Release("1.1", ago=40), Release("1.2", ago=20)
        sources.package(name, "1.0", old, young, Release("1.3", ago=1))
    lock = lock_file("a 1.0", "b 1.0", "c 1.0")
    options = f"""
[options]
exclude-newer = "{moment(30)}"
exclude-newer-span = "P30D"

[options.exclude-newer-package]
b = false
c = {{ timestamp = "0001-01-01T00:00:00Z", span = "P7D" }}
"""
    lock = lock.replace("\n\n[[package]]", f"\n{options}\n[[package]]", 1)
    more = '[tool.uv]\nexclude-newer = "30 days"\n'
    found = fits(_shop("a", "b", "c", lock=lock, more=more))
    assert [found[name][0] for name in "abc"] == ["1.1", "1.3", "1.2"]
    assert found["a"][2] == f"the project leaves out what came after {day(30)}"
    # The lock file keeps the day when the settings name it no more.
    assert fits(_shop("a", "b", "c", lock=lock))["a"][0] == "1.3"


LIST = """\
# Made by hand.
idna==3.4  # held for the old import
attrs==22.1.0 \\
    --hash=sha256:aaaa \\
    --hash=sha256:bbbb
certifi==2024.2.2
legacy===1.0
loose>=1,<2
-r more.txt
--no-binary :all:
"""


def test_a_list_can_move_inside_of_a_major_version(
    fits: Fits, sources: Sources
) -> None:
    # What no line of the list names is not looked at.
    sources.package("idna", "3.4", Release("3.9", needs=("more<2",)), "4.0")
    sources.package("attrs", "22.1.0", "22.2.0", "26.1.0")
    sources.package("certifi", "2024.2.2", "2026.1.1")
    sources.package("legacy", "1.0", "1.2")
    found = fits({"requirements.txt": LIST})
    line = "requirements.txt, line"
    assert found == {
        "idna": ("3.9", "4.0", f"the list names exactly `3.4`, {line} 2"),
        "attrs": ("22.2.0", "26.1.0", f"the list names exactly `22.1.0`, {line} 3"),
        "certifi": ("2026.1.1", None, ""),
        "legacy": ("1.2", None, ""),
    }
    assert not [one for one in sources.addresses if "/more/" in one]


def test_a_list_can_end_in_the_middle_of_a_line(projects: Any) -> None:
    text = "a \\\n  ==1.0\nidna==3.4 \\"
    (project,) = projects({"requirements.txt": text})
    assert {name: str(one.version) for name, one in project.pinned.items()} == {
        "a": "1.0",
        "idna": "3.4",
    }
    assert [one.where.rpartition(" ")[2] for one in project.limits] == ["1", "3"]


def test_a_text_that_is_no_list_is_left_alone(projects: Any) -> None:
    files = {
        "notes.txt": "idna==3.4\nThis is what we use today.\n",
        "empty.txt": "",
        "comment.txt": "# idna==3.4\n",
        "names.in": "idna\nattrs>=22\n",
        "robots.txt": "User-agent: *\nDisallow: /\n",
        "LICENSE.txt": "Copyright\n",
    }
    assert projects(files) == []


@pytest.mark.parametrize(
    "option",
    [
        "--index-url https://packages.example.org/simple",
        "--extra-index-url=https://packages.example.org/simple",
        "-i https://packages.example.org/simple",
        "--find-links ./wheels",
        "-f https://packages.example.org",
    ],
)
def test_a_list_that_names_another_index_is_asked_nowhere(
    projects: Any, fits: Fits, sources: Sources, option: str
) -> None:
    files = {"requirements.txt": f"{option}\nidna==3.4\n"}
    (project,) = projects(files)
    assert (
        project.pinned["idna"].closed == "the project names another index than pypi.org"
    )
    assert fits(files) == {}
    assert sources.asked == []
    (project,) = projects({"a.txt": "-i https://pypi.org/simple/\nidna==3.4\n"})
    assert project.pinned["idna"].closed == ""


OTHER = "https://packages.example.org/simple"
PUBLIC = "https://pypi.org/simple/"


@pytest.mark.parametrize(
    ("settings", "closed"),
    [
        (f'[tool.uv]\nindex-url = "{OTHER}"', True),
        (f'[tool.uv]\nindex-url = "{PUBLIC}"', False),
        (f'[tool.uv]\nextra-index-url = ["{PUBLIC}", "{OTHER}"]', True),
        (f'[[tool.uv.index]]\nurl = "{OTHER}"', True),
        (f'[[tool.uv.index]]\nurl = "{PUBLIC}"\ndefault = true', False),
        # One that is explicit holds only what names it as its source.
        (f'[[tool.uv.index]]\nname = "x"\nurl = "{OTHER}"\nexplicit = true', False),
        (f'[[tool.poetry.source]]\nname = "x"\nurl = "{OTHER}"', True),
        (f'[[tool.pdm.source]]\nname = "x"\nurl = "{OTHER}"', True),
        ('[tool.uv.sources]\nIdna = { index = "x" }', True),
        # What nobody can read could be another one.
        ("[tool.uv]\nindex-url = 7", True),
    ],
)
def test_a_project_that_names_another_index_is_asked_nowhere(
    projects: Any, settings: str, closed: bool
) -> None:
    text = f'[project]\nname = "shop"\ndependencies = ["idna==3.4"]\n{settings}\n'
    (project,) = projects({"pyproject.toml": text})
    assert bool(project.pinned["idna"].closed) is closed
    assert ("idna" in project.closed) is closed


def test_a_lock_file_says_where_each_package_comes_from(projects: Any) -> None:
    sources = {
        "public": 'registry = "https://pypi.org/simple"',
        "slash": 'registry = "https://pypi.org/simple/"',
        "index": 'registry = "https://packages.example.org/simple"',
        "like": 'registry = "https://pypi.org.example.org/simple"',
        "git": 'git = "https://git.example.org/a?rev=1#2"',
        "url": 'url = "https://files.example.org/a.whl"',
        "path": 'path = "a.whl"',
        "directory": 'directory = "a"',
        "nothing": "",
    }
    lock = "version = 1\n" + "".join(
        f'[[package]]\nname = "{name}"\nversion = "1.0"\nsource = {{ {source} }}\n'
        for name, source in sources.items()
    )
    (project,) = projects({"uv.lock": lock})
    another = "it comes from another index than pypi.org"
    assert {name: one.closed for name, one in project.pinned.items()} == {
        "public": "",
        "slash": "",
        "index": another,
        "like": another,
        "git": "it comes from a Git repository",
        "url": "it comes from an address",
        "path": "it comes from a file",
        "directory": "it comes from a folder",
        "nothing": another,
    }


def test_every_part_of_a_workspace_sets_its_limits(projects: Any) -> None:
    lock = lock_file("idna 3.4", "attrs 22.1.0", "ruff 0.5.0", "mypy 1.0")
    lock += (
        '\n[[package]]\nname = "part"\nversion = "0"\nsource = { editable = "p/a" }\n'
    )
    files = {
        "a/uv.lock": lock,
        "a/pyproject.toml": """\
[project]
name = "shop"
dependencies = ["part"]
[dependency-groups]
dev = [{ include-group = "lint" }, "mypy>=1"]
lint = [
  "ruff<1",  # its rules change with each one
  "mypy>=1",
]
[build-system]
requires = ["hatchling>=1"]
""",
        "a/p/a/pyproject.toml": """\
[project]
name = "part"
dependencies = ["idna>=3 ; python_version > '3'"]
[project.optional-dependencies]
more = ["Attrs>=22", "odd\\u003e=1"]
""",
        "other/pyproject.toml": '[project]\nname = "x"\ndependencies = ["idna==3.4"]\n',
        "none/pyproject.toml": "[tool.ruff]\nline-length = 88\n",
    }
    shop, other = projects(files)
    assert {(one.name, one.allowed, one.where, one.remark) for one in shop.limits} == {
        ("part", "", "a/pyproject.toml, line 3", ""),
        ("mypy", ">=1", "a/pyproject.toml, line 5", ""),
        ("ruff", "<1", "a/pyproject.toml, line 7", "its rules change with each one"),
        ("mypy", ">=1", "a/pyproject.toml, line 8", ""),
        ("idna", ">=3", "a/p/a/pyproject.toml, line 3", ""),
        ("attrs", ">=22", "a/p/a/pyproject.toml, line 5", ""),
        ("odd", ">=1", "a/p/a/pyproject.toml", ""),
    }
    assert [one.name for one in shop.to_build] == ["hatchling"]
    assert (other.file, str(other.pinned["idna"].version)) == (
        "other/pyproject.toml",
        "3.4",
    )


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[",
        "version = 1\npackage = 7\n",
        "package = [7, {}, {name = 1}, {name = 'a'}, {version = '1.0'}]\n",
    ],
)
def test_a_broken_lock_file_holds_nothing(projects: Any, text: str) -> None:
    assert projects({"uv.lock": text, "pyproject.toml": text}) == []


@pytest.mark.parametrize(
    ("name", "file", "version"),
    [
        ("a", "a-1.0-py3-none-any.whl", "1.0"),
        ("a", "a-1.0-1-py3-none-any.whl", "1.0"),
        ("a-b", "a_b-1.0.tar.gz", "1.0"),
        ("a-b", "a.B-1.0.zip", "1.0"),
        ("a-b", "a-b-1.0-1.tar.gz", "1.0.post1"),
        ("a", "a-b-1.0.tar.gz", None),
        ("a", "b-1.0.tar.gz", None),
        ("a", "a.tar.gz", None),
        ("a", "a-1.0.tar.bz2", None),
        ("a", "a.whl", None),
        ("a", "a-1.0.whl", None),
        ("a", None, None),
        ("a", 7, None),
    ],
)
def test_the_name_of_a_file_says_which_version_it_is(
    part: Part, sources: Sources, name: str, file: Any, version: str | None
) -> None:
    sources.at(f"https://pypi.org/simple/{name}/", {"files": [{"filename": file}, 7]})
    index = part("python_index").PythonIndex(part("asking").Asking(sources))
    index.load([name])
    assert index.missing == {}
    found = [str(one.version) for one in index.releases(name)]
    assert found == ([version] if version else [])


def test_a_name_with_two_versions_counts_with_the_newest_python(
    fits: Fits, projects: Any, sources: Sources
) -> None:
    sources.package("numpy", "2.2.6", "2.4.6", "2.6.0")
    files = _shop("numpy", lock=lock_file("numpy 2.2.6", "numpy 2.4.6"))
    (project,) = projects(files)
    assert [str(one) for one in project.pinned["numpy"].versions] == ["2.2.6", "2.4.6"]
    assert fits(files)["numpy"][0] == "2.6.0"
