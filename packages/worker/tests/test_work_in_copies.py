"""Nobody goes on before the work of an agent has left its copy.

The server, the queue and several workers are real. A stand-in takes the place of every
model.
"""

from __future__ import annotations

import asyncio
import re
import subprocess
from collections.abc import Awaitable, Callable, Generator
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import pytest

from benethos_officina_worker.copies.folders import remove_folder

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
Call = tuple[str, dict[str, str]]
Play = Generator[list[Call] | str, str]

BUILD, PART, LOOK = "Build it.", "Build a part.", "Say what is there."
BRANCH = re.compile(r"officina/[0-9a-f]{8}/[0-9a-f]{8}")
NAMED = re.compile(rf"Its work is stored in the branch ({BRANCH.pattern})\.")


def _write(name: str) -> Call:
    return "write_file", {"path": f"{name}.txt", "text": f"This is {name}."}


def _spawn(task: str) -> Call:
    return "spawn_agent", {"type": "engineer", "task": task}


class Site:
    """A thread with two runs in its line, and what its agents heard."""

    def __init__(self, line: Any, cast: Any, folder: Path, worker: RunWorker) -> None:
        self.line, self.plays = line, cast.plays
        self.copies, self._repositories = folder / "copies", folder / "repositories"
        self.copies.mkdir()
        self._work = lambda: worker(
            cast, folder, self.copies, repositories=self._repositories
        )
        self.answer = self.found = ""
        self.plays |= {BUILD: self._build, LOOK: self._look}

    def _build(self, _: str) -> Play:
        yield [_write("whole")]
        self.answer = yield [_spawn(PART)]
        # It ends at once. When it knows of a branch that it left out, it hears of it.
        yield "The part is not in it."
        yield "It stays out."

    def _look(self, _: str) -> Play:
        self.found = yield [("read_file", {"path": "whole.txt"})]
        yield "I saw it."

    async def work(self, kind: str, task: str) -> None:
        """Let both runs work, with a worker for each agent that can go on."""
        await self.line.enter(task, kind)
        await self.line.enter(LOOK, "engineer")
        async with self._work(), self._work(), self._work():
            assert await self.line.ended() == ["finished", "finished"]

    async def data(self, kind: str) -> list[dict[str, Any]]:
        """Return what the events of a kind in the first run say."""
        return [one["data"] for one in await self.line.events(0) if one["kind"] == kind]

    def show(self, branch: str, name: str) -> str:
        """Return a file of a branch in the repository of the project."""
        command = ["git", "show", f"{branch}:{name}.txt"]
        folder = self._repositories / "parking"
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True)
        return done.stdout


@pytest.fixture
async def site(
    open_line: Callable[..., Awaitable[Any]],
    make_cast: Callable[..., Any],
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
) -> Site:
    folder = tmp_path / "site"
    (folder / "repositories").mkdir(parents=True)
    trial_repository.rename(folder / "repositories" / "parking")
    line = await open_line(
        name="parking", repository=folder / "repositories" / "parking"
    )
    return Site(line, make_cast([]), folder, run_worker)


async def test_the_work_of_one_that_failed_is_named_and_the_rest_goes_on(
    site: Site,
) -> None:
    def part(_: str) -> Play:
        yield [_write("part")]
        raise RuntimeError

    site.plays[PART] = part
    await site.work("engineer", BUILD)
    assert (named := NAMED.search(site.answer)) is not None
    assert "RuntimeError" in site.answer
    assert site.show(named[1], "part") == "This is part."
    # The one above could store its own work, and the next run begins with it.
    assert "This is whole." in site.found


async def test_a_question_without_an_answer_holds_no_work_back(site: Site) -> None:
    heard = []

    def lead(_: str) -> Play:
        heard.append((yield [_spawn(BUILD)]))
        yield "Done."

    def part(_: str) -> Play:
        yield [_write("part")]
        yield [("ask_above", {"question": "Which one?", "tried": "I looked."})]

    site.plays |= {"Lead it.": lead, PART: part}
    await site.work("lead", "Lead it.")
    assert "Which one?" in site.answer
    # Its copy lay below the one of the agent that did not answer.
    assert (named := NAMED.search(heard[0])) is not None
    assert site.show(named[1], "whole") == "This is whole."
    assert "This is whole." in site.found
    (left,) = await site.data("branch_left")
    assert site.show(left["branch"], "part") == "This is part."


@pytest.mark.confirm_within(5)
async def test_a_copy_that_cannot_be_closed_holds_nobody_up_for_good(
    site: Site,
) -> None:
    def part(_: str) -> Play:
        yield [_write("part")]
        (copy,) = [one.parent for one in site.copies.glob("*/working-copy/part.txt")]
        remove_folder(copy / ".git")
        raise RuntimeError

    site.plays[PART] = part
    await site.work("engineer", BUILD)
    assert "RuntimeError" in site.answer
    assert "branch" not in site.answer
    assert "This is whole." in site.found
    (kept,) = await site.data("copy_kept")
    folder = site.copies / kept["folder"]
    assert (folder / "working-copy" / "part.txt").read_text() == "This is part."
