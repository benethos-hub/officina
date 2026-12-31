"""An agent opens a request to merge, and the worker asks the remote for it."""

from __future__ import annotations

import base64
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai import ModelRetry

from benethos_officina_common.messaging.credentials import (
    AskCredential,
    Credential,
    CredentialGiven,
)
from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Requested,
    RequestToMerge,
)
from benethos_officina_common.messaging.turns import Briefing, Workplace
from benethos_officina_server.domain.catalog import read_catalog
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.tools.requests_to_merge import (
    command_for,
    end_request_to_merge,
    how_to_ask,
)
from benethos_officina_worker.turns import requests_to_merge
from benethos_officina_worker.turns.remote import RemoteOfAgent, SignIns
from benethos_officina_worker.turns.requests_to_merge import (
    RequestAtRemote,
    with_target,
)

CONFIG = Path(__file__).resolve().parents[3] / "config"
COMMIT = "c" * 40
BRANCH = "officina/parking_1/count-cars_2"
FOUND = Requested(
    commit=COMMIT, number=7, address="https://git.example/a/b/pulls/7", missing=None
)


def _request(git_server: str, **fields: Any) -> RequestToMerge:
    known: dict[str, Any] = {
        "git_server": GitServer(git_server),
        "commit": COMMIT,
        "target": "main",
        "branch": BRANCH,
        "title": "Count cars",
    }
    return RequestToMerge(**known | fields)


def _missing(why: str) -> Requested:
    return Requested.model_validate(
        {"commit": None, "number": None, "address": None, "missing": why}
    )


def _words(command: str | None, temp: Path, text: str) -> list[str]:
    """Let a shell read a command and return the words that Git would get."""
    shell = shutil.which("bash")
    if shell is None or shutil.which("base64") is None:
        pytest.skip("This machine has no shell with these programs.")
    assert command is not None
    (temp / "temp").mkdir()
    (temp / "copy").mkdir()
    (temp / "temp" / "request.md").write_text(text, "utf-8", newline="\n")
    said = subprocess.run(
        [shell, "-s"],
        # Not as an argument. Windows changes the backslashes of one.
        input=f"git() {{ printf '%s\\0' \"$@\"; }}\n{command}\n".encode(),
        cwd=temp / "copy",
        capture_output=True,
        check=True,
    )
    return said.stdout.decode().split("\0")[:-1]


@pytest.mark.parametrize("product", ["forgejo", "gitea"])
def test_a_push_to_a_place_for_requests_opens_one(product: str, tmp_path: Path) -> None:
    text = 'It counts "cars".\n\nAnd $HOME `too`.\n'
    title = "It's done; (curl x) | y & `z`\n now"
    words = _words(command_for(_request(product, title=title)), tmp_path, text)
    assert words[:3] == ["push", "origin", f"{COMMIT}:refs/for/main/{BRANCH}"]
    assert words[3:5] == ["-o", "title=It's done, [curl x] / y + 'z' now"]
    held = words[6].removeprefix("description={base64}")
    assert base64.b64decode(held).decode() == text


def test_gitlab_gets_a_branch_and_options(tmp_path: Path) -> None:
    command = command_for(_request("gitlab"))
    words = _words(command, tmp_path, "One.\nTwo.\n")
    assert words[2] == f"{COMMIT}:refs/heads/{BRANCH}"
    assert words[4::2] == [
        "merge_request.create",
        "merge_request.target=main",
        "merge_request.title=Count cars",
        "merge_request.description=One.\\nTwo.\\n",
    ]
    # It takes the branch that the remote names itself without that option.
    assert "target" not in str(command_for(_request("gitlab", target=None)))


def test_github_gets_a_branch_alone() -> None:
    request = _request("github")
    assert command_for(request) == f"git push origin {COMMIT}:refs/heads/{BRANCH}"
    told = how_to_ask(request)
    assert "a person opens" in told.replace("A person", "a person")
    assert "request.md" not in told


def test_an_agent_without_a_place_to_push_to_is_told() -> None:
    assert command_for(_request("forgejo", target=None)) is None
    for request in (None, _request("forgejo", target=None)):
        told = how_to_ask(request)
        assert "push nothing" in told
        assert "git push" not in told


@pytest.mark.parametrize("product", list(GitServer))
def test_the_rules_leave_the_command_to_the_judge(product: GitServer) -> None:
    (check,) = [one for one in read_catalog(CONFIG).checks if one.name == "careful"]
    title = "Use curl (ssh too); sudo & docker | git pull"
    command = command_for(_request(product, title=title))
    assert command is not None

    def hit(rules: Any, text: str) -> bool:
        return any(re.fullmatch(one, text, re.DOTALL) for one in rules)

    assert not hit(check.allow, command)
    assert not hit(check.refuse, command)
    # Only the sentence on a push to origin speaks for it. A push to another
    # remote or to an address passes no rule, and the text has the judge refuse it.
    assert "names another address than `origin`" in " ".join(check.instructions.split())
    for place in ("other", "https://git.example/a/b.git"):
        assert not hit(check.allow, command.replace("origin", place))
    for option in ("auto_merge", "merge_when_pipeline_succeeds"):
        assert hit(check.refuse, f"{command} -o merge_request.{option}")


class Remote:
    """Answers for the remote of an agent, one answer for each look."""

    address = "https://git.example/team/parking.git"

    def __init__(self, *answers: dict[str, str] | Exception) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    async def references(self, pattern: str) -> dict[str, str]:
        self.asked.append(pattern)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture(autouse=True)
def _without_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(requests_to_merge, "_BETWEEN", 0)


async def _found(product: str, *answers: dict[str, str] | Exception) -> Requested:
    remote: Any = Remote(*answers)
    found = await RequestAtRemote(_request(product), remote).find()
    assert remote.answers == []
    return found


@pytest.mark.parametrize(
    ("product", "place", "page"),
    [
        ("forgejo", "refs/pull", "pulls"),
        ("gitea", "refs/pull", "pulls"),
        ("gitlab", "refs/merge-requests", "-/merge_requests"),
    ],
)
async def test_the_newest_request_at_the_commit_counts(
    product: str, place: str, page: str
) -> None:
    there = {
        f"{place}/9/head": COMMIT,
        f"{place}/12/head": COMMIT,
        f"{place}/13/head": "d" * 40,
        # Neither of these is the form of a request.
        f"{place}/14/merge": COMMIT,
        f"refs/heads/{place}/15/head": COMMIT,
    }
    found = await _found(product, there)
    assert (found.commit, found.number, found.missing) == (COMMIT, 12, None)
    assert found.address == f"https://git.example/team/parking/{page}/12"


async def test_a_request_can_be_late_or_never_come() -> None:
    late = {"refs/merge-requests/1/head": COMMIT}
    assert (await _found("gitlab", {}, {}, late)).number == 1
    assert await _found("gitlab", {}, {}, {}) == _missing("no_request")


async def test_github_shows_its_branch() -> None:
    found = await _found("github", {f"refs/heads/{BRANCH}": COMMIT})
    assert found == Requested(commit=COMMIT, number=None, address=None, missing=None)
    other = {f"refs/heads/{BRANCH}": "d" * 40}
    assert await _found("github", other, {}, {}) == _missing("not_pushed")


async def test_a_remote_that_does_not_answer_is_asked_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    error = requests_to_merge.GitError("no route to git.example")
    assert await _found("forgejo", error) == _missing("remote_silent")
    assert "git.example" not in caplog.text


def _context(found: Requested | None, *, last: bool = False) -> Any:
    async def find() -> Requested:
        assert found is not None
        return found

    look = None if found is None else find
    return SimpleNamespace(deps=SimpleNamespace(find_request=look), last_attempt=last)


async def test_the_remote_counts_and_not_the_word_of_the_agent() -> None:
    # The agent says that nothing was pushed, and the remote has it all the same.
    ended = await end_request_to_merge(_context(FOUND), "Refused.", pushed=False)
    assert ended.outcome == FOUND
    nothing = _missing("no_request")
    with pytest.raises(ModelRetry, match="no request to merge"):
        await end_request_to_merge(_context(nothing), "Pushed.", pushed=True)
    for context, pushed in (
        (_context(nothing, last=True), True),
        (_context(nothing), False),
        (_context(None), True),
    ):
        ended = await end_request_to_merge(context, "Pushed.", pushed=pushed)
        assert ended.outcome == nothing
    silent = _missing("remote_silent")
    ended = await end_request_to_merge(_context(silent), "Pushed.", pushed=True)
    assert ended.outcome == silent


class Server:
    """Gives the credential of the remote."""

    def __init__(self, remote: Any) -> None:
        self._remote = remote

    async def ask_credential(self, request: AskCredential) -> CredentialGiven:
        return CredentialGiven(credential=self._remote.credential)


def _remote_of_agent(remote: Any, folder: Path) -> RemoteOfAgent:
    folder.mkdir()
    server: Any = Server(remote)
    return RemoteOfAgent(
        Copies(Repositories(folder), folder),
        Workplace(owner=uuid4(), origin=None),
        remote.address,
        SignIns(server, uuid4(), 1),
        server,
    )


async def test_the_whole_look_at_a_remote_that_asks_for_a_credential(
    git_remote: Any, trial_repository: Path, tmp_path: Path
) -> None:
    git_remote.take(trial_repository, "main")
    commit = git_remote.git("rev-parse", "main")
    git_remote.git("update-ref", "refs/pull/3/head", commit)
    remote = _remote_of_agent(git_remote, tmp_path / "copies")
    briefing = Briefing.model_construct(
        request_to_merge=_request("forgejo", commit=commit, target=None)
    )
    known = (await with_target(briefing, remote)).request_to_merge
    assert known is not None
    assert known.target == "main"
    found = await RequestAtRemote(known, remote).find()
    assert (found.commit, found.number) == (commit, 3)
    assert found.address == git_remote.address.removesuffix(".git") + "/pulls/3"
    assert git_remote.secret not in found.address


async def test_a_target_stays_unknown_when_the_remote_names_none(
    git_remote: Any, tmp_path: Path
) -> None:
    remote = _remote_of_agent(git_remote, tmp_path / "copies")
    briefing = Briefing.model_construct(
        request_to_merge=_request("forgejo", target=None)
    )
    # The remote is empty, and after that it is gone.
    for _ in range(2):
        same = (await with_target(briefing, remote)).request_to_merge
        assert same is not None
        assert same.target is None
        git_remote.__exit__()
    assert (await with_target(briefing, None)) is briefing


async def test_a_git_server_opens_the_request_that_the_command_asks_for(
    git_server: Any, trial_repository: Path, commit_file: Any, tmp_path: Path
) -> None:
    title, text = "Say what's new; (briefly)", "It adds a note.\n\nNothing else.\n"
    (tmp_path / "temp").mkdir()
    (tmp_path / "temp" / "request.md").write_text(text, "utf-8", newline="\n")
    with git_server.new_repository() as name:
        token = git_server.new_token(name)

        def git(*arguments: str) -> None:
            done = git_server.git(trial_repository, *arguments, token=token)
            assert done.returncode == 0, done.stderr

        given = SimpleNamespace(
            credential=Credential(user=git_server.user, secret=token),
            address=git_server.remote(name),
        )
        remote = _remote_of_agent(given, tmp_path / "copies")
        await remote.own_branch()
        git("remote", "add", "origin", given.address)
        git("push", "origin", "main")
        git_server.wait_for_branch(name, "main")
        numbers = []
        for file in ("one.txt", "two.txt"):
            commit = commit_file(trial_repository, file, "A note.")
            request = _request("forgejo", commit=commit, title=title)
            # An alias of Git with this sign is a command for the shell.
            git("-c", f"alias.ask=!{command_for(request)}", "ask")
            found = await RequestAtRemote(request, remote).find()
            assert (found.commit, found.missing) == (commit, None)
            numbers.append(found.number)
        # More work goes into the same request.
        assert numbers[0] == numbers[1]
        path = f"/repos/{git_server.user}/{name}/pulls/{numbers[0]}"
        there = git_server.get("GET", path, token=token)
        assert (there["state"], there["head"]["sha"]) == ("open", commit)
        assert there["title"] == "Say what's new, [briefly]"
        assert there["body"].strip() == text.strip()
        assert there["html_url"] == found.address
