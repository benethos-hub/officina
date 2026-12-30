"""What programs keep from one command to the next lies in the workplace.

``/tmp`` of a container is too small for the packages of a project.
"""

from __future__ import annotations

import zipfile
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.containers import Box, Containers
from benethos_officina_worker.shared.parts import Parts

RUN = uuid4()
PACKAGE = "trial-1.0-py3-none-any.whl"
ABOUT = "trial-1.0.dist-info"
# More megabytes than ``/tmp`` holds.
LARGE = 300

Works = Callable[..., Awaitable[str]]


@pytest.fixture
def parts(image_for_commands: str, trial_repository: Path, tmp_path: Path) -> Parts:
    """The workplace that the commands of a test run in."""
    folder = tmp_path / "copies"
    folder.mkdir()
    copies = Copies(Repositories(trial_repository), folder)
    return copies.open(RUN, Workplace(owner=RUN, origin=None), new=True)


@pytest.fixture
async def works(
    parts: Parts, image_for_commands: str, trial_repository: Path
) -> AsyncIterator[Works]:
    """Run a command, which has to work, and return what it said."""
    containers = Containers(image_for_commands)
    copies = Copies(Repositories(trial_repository), parts.folder.parent, containers)
    workplace = Workplace(owner=RUN, origin=None)

    async def run(command: str, network: bool = False) -> str:
        ended = await copies.command(workplace, command, network=network, within=60)
        assert ended.code == 0, ended.output
        return ended.output.strip()

    yield run
    containers.remove(f"officina-{RUN.hex}")


def _write_package(folder: Path, megabytes: int = LARGE) -> None:
    """Write a package that is small as a file and large when it is installed."""
    texts = {
        "trial/__init__.py": "",
        f"{ABOUT}/METADATA": "Metadata-Version: 2.1\nName: trial\nVersion: 1.0\n",
        f"{ABOUT}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\n"
        "Tag: py3-none-any\n",
    }
    record = f"{ABOUT}/RECORD"
    names = [*texts, "trial/large.bin", record]
    texts[record] = "".join(f"{name},,\n" for name in names)
    with zipfile.ZipFile(folder / PACKAGE, "w", zipfile.ZIP_DEFLATED) as package:
        for name, text in texts.items():
            package.writestr(name, text)
        with package.open("trial/large.bin", "w") as large:
            for _ in range(megabytes):
                large.write(bytes(1_000_000))


async def test_two_environments_share_a_package_that_tmp_cannot_hold(
    parts: Parts, works: Works
) -> None:
    _write_package(parts.temp)
    for name in ("first", "second"):
        await works(
            f"cd ../temp && uv venv -q {name}"
            f" && uv pip install -q --offline --python {name} ./{PACKAGE}"
        )
    # The second command found the package in the cache. So there is one file on the
    # disk, and both environments hold it.
    large = "lib/python3.*/site-packages/trial/large.bin"
    await works(f"cd ../temp && test first/{large} -ef second/{large}")
    assert int(await works("du -sk /tmp | cut -f1")) < 100


async def test_pip_installs_a_package_that_tmp_cannot_hold(
    parts: Parts, works: Works
) -> None:
    _write_package(parts.temp)
    await works(f"pip install -q --no-index ../temp/{PACKAGE}")
    where = await works("python -c 'import trial; print(trial.__file__)'")
    assert where.startswith("/workplace/.cache/python/lib/")
    assert int(await works("du -sk /tmp | cut -f1")) < 100
    # None of it is in the way of an agent that looks at its workplace.
    assert await works("git status --short; ls ..") == "skills\ntemp\nworking-copy"


async def test_what_is_installed_with_a_network_runs_without_one(
    parts: Parts, works: Works
) -> None:
    """An agent with a network prepares the copy for those that it spawns."""
    _write_package(parts.temp, megabytes=1)
    about = '[project]\nname = "parking"\nversion = "1.0"\n'
    (parts.working_copy / "pyproject.toml").write_text(about)
    add = f"uv venv -q && uv pip install -q --offline ../temp/{PACKAGE}"
    await works(add, network=True)
    where = "python -c 'import trial; print(trial.__file__)'"
    found = await works(f"uv run --no-sync {where}")
    assert found.startswith("/workplace/working-copy/.venv/lib/")
    # Git does not see the environment, also when the project does not name it.
    assert await works("git status --short") == "?? pyproject.toml"


async def test_a_program_in_a_file_for_work_in_between_runs(works: Works) -> None:
    program = await works(
        r"f=$(mktemp) && printf '#!/bin/sh\necho it runs' > $f && chmod +x $f"
        " && echo $f"
    )
    assert program.startswith("/workplace/.cache/")
    assert await works(program) == "it runs"
    # An agent that tidies up gets the folder back.
    await works("rm -r ../.cache")
    assert (await works("mktemp")).startswith("/workplace/.cache/")


async def test_a_setting_of_git_does_not_last_as_long_as_the_workplace(
    parts: Parts, works: Works
) -> None:
    # Git can start a program that such a setting names, also for ``git status``.
    await works("git config --global core.pager cat")
    assert await works("ls -A $HOME") == ".gitconfig"
    assert list(parts.folder.rglob(".gitconfig")) == []


async def test_work_from_an_agent_below_needs_no_room_in_tmp(
    parts: Parts, works: Works, trial_repository: Path, image_for_commands: str
) -> None:
    containers = Containers(image_for_commands)
    copies = Copies(Repositories(trial_repository), parts.folder.parent, containers)
    below = Workplace(owner=uuid4(), origin=RUN)
    copy = copies.open(RUN, below, new=True).working_copy
    (copy / "below.txt").write_text("words")
    # The agent above tidied up, and ``/tmp`` of its container is full.
    await works(
        "rm -r ../.cache; dd if=/dev/zero of=/tmp/full bs=1M status=none || true"
    )
    stored = copies.store(RUN, below)
    assert stored is not None
    copies.remove(below)
    assert await works(f"git show {stored.branch}:below.txt") == "words"
    assert await works("ls -A ../.cache") == ""


def test_a_box_without_a_folder_for_it_sets_nothing() -> None:
    assert Box("a", Path()).keeps_at == "/tmp"
    assert Box("a", Path()).variables == {}
    kept = Box("a", Path(), keeps="kept").variables
    assert set(kept.values()) == {"/workplace/kept", "/workplace/kept/python"}
