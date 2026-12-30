"""The judge of a command reads a script in the workplace before it decides."""

from __future__ import annotations

import asyncio
import secrets
import sys
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr
from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

from agent_xt_agents.agent import build_agent
from agent_xt_agents.commands import scripts as module
from agent_xt_agents.commands.check import CommandCheck, Verdict
from agent_xt_agents.commands.scripts import Scripts
from agent_xt_agents.copies.copies import Copies
from agent_xt_agents.copies.repositories import Repositories
from agent_xt_agents.shared.containers import Containers, Ended
from agent_xt_agents.shared.parts import Parts, is_of_git
from agent_xt_agents.shared.signing_in import SignIn
from agent_xt_agents.tools import changes
from agent_xt_agents.tools.calls import Tree
from agent_xt_agents.tools.surroundings import Surroundings
from agent_xt_agents.turns.commands import CommandsOfAgent, commands_for
from agent_xt_agents.turns.remote import RemoteOfAgent
from agent_xt_agents.turns.reporting import Reporter
from agent_xt_common.descriptions.agent_types import AgentType
from agent_xt_common.descriptions.checks import Check
from agent_xt_common.messaging.credentials import Credential
from agent_xt_common.messaging.events import CommandChecked, Event
from agent_xt_common.messaging.turns import Briefing, Workplace
from agent_xt_common.texts import MAX_TEXT

ADDRESS = "https://git.example.org/one/parking.git"
# Made anew for each run of the tests.
SECRET = secrets.token_hex(20)
SIGN_IN = SignIn(ADDRESS, Credential(user="one", secret=SecretStr(SECRET)))
OUTSIDE = "Only files below /workplace can be read."
OF_GIT = "What lies in a folder .git is not shown."
MISSING = "There is no file {}. The command begins in /workplace/working-copy."
CUT = "[The file goes on. You have not seen the rest and do not know what it does.]"

CHECK = Check(
    name="careful",
    description="For work in a repository.",
    allow=("ls",),
    refuse=("rm .*",),
    judge="small",
    person=True,
    instructions="Look well.",
)
KIND = AgentType(
    name="engineer",
    description="Changes files.",
    model="default",
    tools=("run_command", "write_file"),
    spawns=(),
    workplace="own",
    checks="careful",
    instructions="Work.",
)
FILES = {
    "outside.txt": "private words",
    "place/working-copy/run.py": "in the copy",
    "place/working-copy/.check/env.sh": "in a folder",
    "place/working-copy/.git/config": "[core]",
    "place/working-copy/inner/.git/config": "[core]",
    "place/temp/overlaps.py": "in between",
    "place/temp/deep/more.py": "deeper",
    "place/temp/run.py": "beside deep",
    "place/temp/empty.py": "",
    "place/skills/letter/make.py": "of a skill",
}


@pytest.fixture
def parts(tmp_path: Path) -> Parts:
    """A workplace with a copy, and a file outside of it."""
    for name, text in FILES.items():
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    return Parts(tmp_path / "place")


def _link(place: Path, target: Path) -> None:
    try:
        place.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this system lets the user create no links")


async def _refused(parts: Parts, path: str) -> str:
    with pytest.raises(ToolFailed) as failed:
        await Scripts(parts).read_script(path)
    return failed.value.message


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("run.py", "in the copy"),
        ("./.check/env.sh", "in a folder"),
        ("../temp/overlaps.py", "in between"),
        ("../skills/letter/make.py", "of a skill"),
        ("/workplace/temp/overlaps.py", "in between"),
        ("/workplace/working-copy/../temp/run.py", "beside deep"),
        ("../temp/empty.py", "The file is empty."),
    ],
)
async def test_a_path_is_one_as_the_command_would_use_it(
    path: str, text: str, parts: Parts
) -> None:
    assert await Scripts(parts).read_script(path) == text


async def test_without_a_copy_a_path_begins_in_the_part_for_work(parts: Parts) -> None:
    parts = Parts(parts.folder, has_copy=False)
    assert await Scripts(parts).read_script("overlaps.py") == "in between"
    assert await _refused(parts, "gone.py") == (
        "There is no file gone.py. The command begins in /workplace/temp."
    )


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("../../outside.txt", OUTSIDE),
        ("/workplace/../outside.txt", OUTSIDE),
        ("/etc/passwd", OUTSIDE),
        ("//server/share/run.py", OUTSIDE),
        ("a\0b", OUTSIDE),
        ("gone.py", MISSING.format("gone.py")),
        ("run.py/more.py", MISSING.format("run.py/more.py")),
        (".check", ".check is a folder. Name a file."),
        ("/workplace", "/workplace is a folder. Name a file."),
        (".git/config", OF_GIT),
        (".check/../.git/config", OF_GIT),
        ("inner/.git/config", OF_GIT),
        ("/workplace/working-copy/.git/config", OF_GIT),
    ],
)
async def test_what_the_judge_does_not_read_is_refused_in_a_sentence(
    path: str, reason: str, parts: Parts
) -> None:
    assert await _refused(parts, path) == reason


@pytest.mark.parametrize("content", [b"\x89PNG\r\n\x1a\n", b"a\0b", b"gr\xfc\xdfe"])
async def test_a_file_that_is_no_text_says_so(content: bytes, parts: Parts) -> None:
    (parts.temp / "x").write_bytes(content)
    assert await _refused(parts, "../temp/x") == "../temp/x is no text in UTF-8."


async def test_a_long_file_is_cut_and_says_so(parts: Parts) -> None:
    file = parts.temp / "long.py"
    file.write_text("a" * 15_800)
    assert await Scripts(parts).read_script("../temp/long.py") == "a" * 15_800
    # The part that is read ends in the middle of a character.
    for text in ("b" * 15_801, "aa" + "\u00fc" * 40_000):
        file.write_text(text, encoding="utf-8")
        read = await Scripts(parts).read_script("../temp/long.py")
        begin, _, note = read.rpartition("\n")
        assert begin == text[:15_800]
        assert note == CUT
        assert len(read) <= MAX_TEXT


async def test_a_link_out_of_the_workplace_is_not_followed(
    tmp_path: Path, parts: Parts
) -> None:
    _link(parts.temp / "link.txt", tmp_path / "outside.txt")
    _link(parts.temp / "folder", tmp_path)
    _link(parts.temp / "git", parts.working_copy / ".git")
    assert await _refused(parts, "../temp/link.txt") == OUTSIDE
    assert await _refused(parts, "../temp/folder/outside.txt") == OUTSIDE
    assert await _refused(parts, "../temp/git/config") == OF_GIT


@pytest.mark.skipif(sys.platform == "win32", reason="Windows goes up from the link")
async def test_a_link_leads_to_the_file_that_the_command_would_run(
    parts: Parts,
) -> None:
    _link(parts.working_copy / "link", parts.temp / "deep")
    scripts = Scripts(parts)
    assert await scripts.read_script("link/more.py") == "deeper"
    # The shell goes up from where the link leads, and not to run.py in the copy.
    assert await scripts.read_script("link/../run.py") == "beside deep"


@pytest.mark.skipif(sys.platform == "win32", reason="no command runs there meanwhile")
@pytest.mark.parametrize("path", ["temp/deep", "temp/deep/more.py"])
async def test_a_link_that_turns_up_after_the_look_is_not_followed(
    path: str, tmp_path: Path, parts: Parts, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "more.py").write_text("private words")

    def look_and_change(place: Path) -> bool:
        changed = parts.folder / path
        changed.rename(parts.folder / "away")
        changed.symlink_to(tmp_path if changed.name == "deep" else tmp_path / "more.py")
        return is_of_git(place)

    monkeypatch.setattr(module, "is_of_git", look_and_change)
    assert await _refused(parts, "../temp/deep/more.py") == (
        "../temp/deep/more.py cannot be read."
    )


class Judge:
    """Stands in for the model. It reads files and decides by what stands in them.

    ``asks`` holds the paths that it asks for in each of its answers.
    """

    def __init__(self, *asks: tuple[str, ...], slow: bool = False) -> None:
        self._asks = asks
        self._slow = slow
        self.answers = 0
        self.read: list[str] = []

    async def __call__(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> ModelResponse:
        self.read += [
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        ]
        self.answers += 1
        if self.read and self._slow:
            await asyncio.sleep(60)
        if self.answers <= len(self._asks):
            paths = self._asks[self.answers - 1]
            calls = [ToolCallPart("read_script", {"path": one}) for one in paths]
        else:
            harm = any("harm" in one for one in self.read)
            verdict = {"reason": "I looked.", "verdict": "refuse" if harm else "allow"}
            calls = [ToolCallPart(info.output_tools[0].name, verdict)]
        return ModelResponse(calls, usage=RequestUsage(input_tokens=9, output_tokens=4))


async def _verdict(
    judge: Judge, parts: Parts, command: str = "make", **fields: Any
) -> Verdict:
    check = CommandCheck(CHECK, KIND, "Look.", lambda _: FunctionModel(judge), **fields)
    return await check.verdict_on(command, Scripts(parts))


@pytest.mark.parametrize(
    ("text", "decision"), [("print(1)", "allow"), ("harm()", "refuse")]
)
async def test_the_judge_decides_by_what_the_scripts_do(
    text: str, decision: Any, parts: Parts
) -> None:
    (parts.temp / "x.py").write_text(text)
    judge = Judge(("../temp/x.py",), (".check/env.sh",))
    command = ". .check/env.sh && cd ../temp && python x.py"
    verdict = await _verdict(judge, parts, command)
    # Every request to the judge counts.
    assert verdict == Verdict("judge", decision, "I looked.", 27, 12)
    assert judge.read == [text, "in a folder"]


@pytest.mark.parametrize(
    "asks",
    [
        [("run.py",), (".check/env.sh",), ("../temp/run.py",), ("../temp/x.py",)],
        [("run.py", ".check/env.sh", "../temp/run.py", "../temp/x.py")],
    ],
)
async def test_the_judge_reads_three_files_for_one_command(
    asks: list[tuple[str, ...]], parts: Parts
) -> None:
    (parts.temp / "x.py").write_text("harm()")
    judge = Judge(*asks)
    assert (await _verdict(judge, parts)).decision == "allow"
    assert judge.read == [
        "in the copy",
        "in a folder",
        "beside deep",
        "You have read 3 files for this command. Decide now.",
    ]
    # The next command begins anew.
    assert (await _verdict(Judge(("../temp/x.py",)), parts)).decision == "refuse"


async def test_a_path_that_was_wrong_does_not_count_as_a_file(parts: Parts) -> None:
    wrong, right = ("overlaps.py",), ("../temp/overlaps.py",)
    judge = Judge(wrong, right, wrong, right, wrong, right)
    assert (await _verdict(judge, parts)).decision == "allow"
    assert judge.read == [MISSING.format("overlaps.py"), "in between"] * 3


async def test_a_judge_that_only_reads_counts_as_unsure(parts: Parts) -> None:
    judge = Judge(*[("run.py",)] * 20)
    verdict = await _verdict(judge, parts)
    assert (verdict.stage, verdict.decision) == ("judge", "unsure")
    assert judge.answers == 7
    assert (verdict.input_tokens, verdict.output_tokens) == (63, 28)


async def test_the_time_limit_holds_for_the_whole_verdict(parts: Parts) -> None:
    judge = Judge(("run.py",), slow=True)
    verdict = await _verdict(judge, parts, judge_within=0.2)
    assert verdict.decision == "unsure"
    assert (judge.answers, judge.read) == (2, ["in the copy"])


async def test_nothing_is_read_for_a_command_that_a_rule_decides(parts: Parts) -> None:
    judge = Judge(("run.py",))
    for command in ("ls", "rm run.py"):
        assert (await _verdict(judge, parts, command)).stage == "rules"
    assert (judge.answers, judge.read) == (0, [])


class SignIns:
    """Gives the credential of the project."""

    async def ask(self, address: str, use: str) -> SignIn:
        assert (address, use) == (ADDRESS, "agent")
        return SIGN_IN


class Turn:
    """The commands of an agent whose judge is a stand-in."""

    def __init__(self, folder: Path, judge: Judge, *, has_copy: bool = True) -> None:
        self.events: list[Event] = []
        self.workplace = Workplace(owner=uuid4(), has_copy=has_copy, origin=None)
        self.parts = Parts(folder / str(self.workplace.owner), has_copy=has_copy)
        (self.parts.folder / self.parts.first).mkdir(parents=True)
        self.parts.make()
        self.briefing = Briefing.model_construct(
            type=KIND,
            check=CHECK,
            task="Look.",
            instructions=None,
            thread_branch=None,
            lacks_repository=False,
            project_id=None,
            spawns=(),
            workflows=(),
            workflow=None,
            console=None,
        )
        self._judge = judge
        self._copies = Copies(Repositories(folder), folder, Containers("no-image"))
        self._reporter = Reporter(uuid4(), uuid4(), 1, 0, self._report)

    async def _report(self, event: Event) -> None:
        self.events.append(event)

    async def remote(self) -> RemoteOfAgent:
        """Return a remote for which the project has a credential."""
        sign_ins: Any = SignIns()
        remote = RemoteOfAgent(
            self._copies, self.workplace, ADDRESS, sign_ins, self._reporter
        )
        await remote.begin()
        return remote

    def commands(self, remote: RemoteOfAgent | None = None) -> CommandsOfAgent:
        commands = commands_for(
            self.briefing,
            self._copies,
            self.workplace,
            lambda _: FunctionModel(self._judge),
            self._reporter,
            remote,
        )
        assert commands is not None
        return commands


@pytest.mark.parametrize("has_copy", [True, False])
async def test_the_judge_never_sees_the_credential_of_the_remote(
    has_copy: bool, tmp_path: Path
) -> None:
    judge = Judge(("push.sh",), ("long.sh",))
    turn = Turn(tmp_path, judge, has_copy=has_copy)
    # The command begins in this part.
    begins = turn.parts.folder / turn.parts.first
    (begins / "push.sh").write_text(f"echo {SECRET} | send")
    # The text is cut behind the first eight signs of the credential.
    (begins / "long.sh").write_text("a" * 15_792 + SECRET)
    commands = turn.commands(await turn.remote())
    verdict = await commands.check("one", "sh push.sh; sh long.sh")
    assert verdict.decision == "allow"
    short, long = judge.read
    assert short == "echo [credential] | send"
    assert long == "a" * 15_792 + f"[credent\n{CUT}"
    (checked,) = turn.events
    assert isinstance(checked, CommandChecked)
    assert checked.data.reason.text == "I looked."


async def test_a_script_that_the_same_answer_writes_is_there_for_the_judge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    judge = Judge(("../temp/x.py",))
    turn = Turn(tmp_path, judge)
    told: list[str] = []
    write_text = changes.write_text

    def write_slowly(*arguments: Any) -> str:
        time.sleep(0.1)
        return write_text(*arguments)

    async def ran(*_: Any, **__: Any) -> Ended:
        return Ended(0, "")

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        told.extend(
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        )
        if told:
            return ModelResponse([TextPart("Done.")])
        script = {"path": "../temp/x.py", "text": "print(1)"}
        command = {"command": "python ../temp/x.py"}
        return ModelResponse(
            [ToolCallPart("write_file", script), ToolCallPart("run_command", command)]
        )

    monkeypatch.setattr(changes, "write_text", write_slowly)
    monkeypatch.setattr(Copies, "command", ran)
    no_server: Any = None
    tree = Tree(no_server, uuid4(), 1)
    around = Surroundings(turn.parts, tree, commands=turn.commands())
    await build_agent(turn.briefing, FunctionModel(answer)).run("Look.", deps=around)
    assert judge.read == ["print(1)"]
    assert told == [
        "../temp/x.py was made.",
        "The command ended with exit code 0. It wrote nothing.",
    ]
