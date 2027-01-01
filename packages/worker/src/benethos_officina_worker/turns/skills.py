"""The skills of one agent in one turn. The server has them."""

from __future__ import annotations

import asyncio
import os
import time
from collections import defaultdict
from collections.abc import Iterable, Mapping
from contextlib import suppress
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import TypeAdapter, ValidationError
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.descriptions.skills import SkillPath
from benethos_officina_common.messaging.event_data import (
    MissingNeeds,
    SkillLoadEndedData,
)
from benethos_officina_common.messaging.events import SkillLoadEnded
from benethos_officina_common.messaging.files import parts_of
from benethos_officina_common.messaging.skills import (
    LoadSkill,
    ReadSkillPart,
    SkillLoaded,
    SkillPartRead,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.shared.below import (
    entries_of,
    move,
    open_to_read,
    remove_whole,
    root_of,
    write,
)
from benethos_officina_worker.shared.containers import ContainerError
from benethos_officina_worker.shared.contents import Contents
from benethos_officina_worker.shared.parts import SKILLS, PartGoneError, Parts
from benethos_officina_worker.tools.calls import given_id
from benethos_officina_worker.tools.skills import in_words
from benethos_officina_worker.tools.surroundings import LoadedSkill, Skills
from benethos_officina_worker.turns.reporting import Reporter

# The files that can be run as programs. The format gives them this folder.
_PROGRAMS = "scripts/"
# How often a skill is brought to its place, and the seconds between two attempts.
_ATTEMPTS, _PAUSE = 10, 0.05
_PATH: TypeAdapter[str] = TypeAdapter(SkillPath)


class SkillServer(Protocol):
    """What the server is asked for skills. Each raises ``TurnOverError``."""

    async def load_skill(self, request: LoadSkill) -> SkillLoaded | NotAllowed: ...

    async def read_skill(
        self, request: ReadSkillPart
    ) -> SkillPartRead | NotAllowed: ...


def skills_for(
    briefing: Briefing,
    server: SkillServer,
    agent_id: UUID,
    reporter: Reporter,
    contents: Contents | None,
) -> Skills | None:
    """Return the skills of an agent, or ``None`` when it may use none."""
    if not briefing.skills:
        return None
    return SkillsAtServer(server, agent_id, briefing, reporter, contents)


class SkillsAtServer:
    """Loads skills from the server. Their files travel in parts.

    ``contents`` says what the image of the sandbox holds. An agent that runs no
    commands has none.
    """

    def __init__(
        self,
        server: SkillServer,
        agent_id: UUID,
        briefing: Briefing,
        reporter: Reporter,
        contents: Contents | None = None,
    ) -> None:
        self._server = server
        self._agent_id = agent_id
        self._turn = briefing.turn
        self._names = {one.name for one in briefing.skills}
        self._network = briefing.type.network
        self._reporter = reporter
        self._contents = contents
        # An agent reads a long file in pieces, one call after another.
        self._last: tuple[tuple[str, str], bytes] | None = None
        # The files of each skill that this turn put into the workplace or compared.
        self._files: dict[str, dict[str, bytes]] = {}

    async def load(self, call_id: str, name: str, parts: Parts | None) -> LoadedSkill:
        answer = await self._ask_for(name)
        missing = None
        try:
            missing = await self._missing(answer)
            self._refuse_without(missing)
            if parts is not None:
                self._files[name] = await self._files_of(name, answer)
                await self._put_into(parts, name)
        except (ToolFailed, ContainerError, PartGoneError) as error:
            await self._report(call_id, name, missing, loaded=False)
            raise ToolFailed(f"The skill {name} is not loaded. {error}") from None
        await self._report(call_id, name, missing, loaded=True)
        folder = None if parts is None else f"../{SKILLS}/{name}"
        return LoadedSkill(answer, folder, missing)

    async def restore(self, parts: Parts) -> tuple[str, ...]:
        try:
            names = await asyncio.to_thread(_names_in, parts, self._names)
            for name in names:
                if name not in self._files:
                    # An earlier turn loaded it.
                    answer = await self._ask_for(name)
                    self._files[name] = await self._files_of(name, answer)
                await self._put_into(parts, name)
            return tuple(names)
        except (ToolFailed, PartGoneError) as error:
            raise ToolFailed(
                f"The command names the folder ../{SKILLS} and did not run, since a"
                f" skill there could not be compared with what was loaded. {error}"
            ) from None

    async def _ask_for(self, name: str) -> SkillLoaded:
        self._refuse_unknown(name)
        answer = await self._server.load_skill(
            LoadSkill(agent_id=self._agent_id, turn=self._turn, name=name)
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        return answer

    async def read(self, name: str, path: str) -> bytes:
        self._refuse_unknown(name)
        try:
            _PATH.validate_python(path)
        except ValidationError:
            raise ToolFailed(f"The skill {name} has no file {path}.") from None
        if self._last is None or self._last[0] != (name, path):
            self._last = ((name, path), await self._whole(name, path))
        return self._last[1]

    async def _whole(self, name: str, path: str) -> bytes:
        first = await self._part(name, path, 1)
        parts = [first.content]
        for number in range(2, parts_of(first.file.size) + 1):
            parts.append((await self._part(name, path, number)).content)
        return b"".join(parts)

    async def _missing(self, skill: SkillLoaded) -> MissingNeeds | None:
        """Look for what a skill needs. For an agent without commands nobody looks."""
        if self._contents is None:
            return None
        lacks = self._contents.lacks
        return MissingNeeds(
            programs=await asyncio.to_thread(lacks, "program", skill.programs),
            python_packages=await asyncio.to_thread(
                lacks, "package", skill.python_packages
            ),
        )

    def _refuse_without(self, missing: MissingNeeds | None) -> None:
        """Raise ``ToolFailed`` when something is missing that cannot be added."""
        if not self._network and (what := in_words(missing)):
            raise ToolFailed(
                f"Your sandbox lacks what it needs: {what}. Your"
                " commands have no network, so you cannot add it. Go on without the"
                " skill and say so in your answer."
            )

    async def _report(
        self, call_id: str, name: str, missing: MissingNeeds | None, *, loaded: bool
    ) -> None:
        data = SkillLoadEndedData(
            call_id=given_id(call_id), skill=name, loaded=loaded, missing=missing
        )
        await self._reporter.add(SkillLoadEnded, data)

    async def _files_of(self, name: str, skill: SkillLoaded) -> dict[str, bytes]:
        return {one.path: await self._whole(name, one.path) for one in skill.files}

    async def _put_into(self, parts: Parts, name: str) -> None:
        """Put the files of a skill into a workplace, in place of what lies there."""
        try:
            await asyncio.to_thread(_put, parts, name, self._files[name])
        except OSError:
            raise ToolFailed(
                f"Its files could not be written into the folder ../{SKILLS}/{name}."
                " Look at what stands in the way there."
            ) from None

    async def _part(self, name: str, path: str, number: int) -> SkillPartRead:
        answer = await self._server.read_skill(
            ReadSkillPart(
                agent_id=self._agent_id,
                turn=self._turn,
                name=name,
                path=path,
                number=number,
            )
        )
        if isinstance(answer, NotAllowed):
            raise ToolFailed(answer.reason)
        return answer

    def _refuse_unknown(self, name: str) -> None:
        # The server says the same. A name can also be none that it would take.
        if name not in self._names:
            raise ToolFailed(f"There is no skill {name} that you can use.")


def _names_in(parts: Parts, names: Iterable[str]) -> list[str]:
    """Return which of the skills have something in their place in the workplace."""
    root = root_of(parts.skills)
    return [name for name in sorted(names) if os.path.lexists(root / name)]


def _put(parts: Parts, name: str, files: Mapping[str, bytes]) -> None:
    """Put the files of a skill into its folder, in place of what lies there.

    Agents that share a workplace load the same skill, each at a worker of its own. What
    one of them reads or runs there must not go away. So a folder that holds these files
    and nothing else stays as it is. Any other one gives way to a whole new one.
    """
    # A command can have put a link in the place of each of these folders.
    root = root_of(parts.skills)
    folder = root / name
    if _holds(root, folder, files):
        return
    # The name of a skill never begins with a dot.
    beside = root / f".{name}-{uuid4().hex}"
    try:
        for path, content in files.items():
            place = beside / "new" / path
            write(root, place, content, runs=path.startswith(_PROGRAMS))
        for number in range(_ATTEMPTS):
            # This fails when something lies there.
            with suppress(OSError):
                move(root, beside / "new", folder)
                return
            if _holds(root, folder, files):
                # Another worker was faster.
                return
            try:
                move(root, folder, beside / f"old-{number}")
            except OSError:
                # Another worker is at it.
                time.sleep(_PAUSE)
        raise OSError("The folder of a skill does not give way.")
    finally:
        with suppress(OSError):
            remove_whole(root, beside)


def _holds(root: Path, folder: Path, files: Mapping[str, bytes]) -> bool:
    """Say whether a folder holds these files and nothing else."""
    names: defaultdict[Path, set[str]] = defaultdict(set)
    for path in files:
        place = folder / path
        while place != folder:
            names[place.parent].add(place.name)
            place = place.parent
    try:
        # Each of the files is opened below. So the number of names tells of any other.
        return all(
            entries_of(root, one, 0)[1] == len(inside) for one, inside in names.items()
        ) and all(
            _begin_of(root, folder / path, len(content) + 1) == content
            for path, content in files.items()
        )
    except OSError:
        return False


def _begin_of(root: Path, file: Path, most: int) -> bytes:
    with open_to_read(root, file) as opened:
        return opened.read(most)
