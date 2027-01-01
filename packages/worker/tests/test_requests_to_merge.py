"""The worker opens a request to merge and says what this push made."""

from __future__ import annotations

import base64
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any, TypeVar
from uuid import uuid4

import pytest
from pydantic import SecretStr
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
from benethos_officina_common.messaging.turns import Briefing, Source, Workplace
from benethos_officina_server.domain.catalog import read_catalog
from benethos_officina_worker.commands.check import by_rules
from benethos_officina_worker.copies import remotes
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import GitError
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.tools.requests_to_merge import (
    MAX_REQUEST,
    end_request_to_merge,
    how_to_ask,
)
from benethos_officina_worker.turns import commands, requests_to_merge
from benethos_officina_worker.turns.remote import RemoteOfAgent, SignIns
from benethos_officina_worker.turns.requests_to_merge import (
    RequestAtRemote,
    request_for,
)
from example_config import CONFIG
from given_messages import given, usual

T = TypeVar("T")

COMMIT, OTHER = "c" * 40, "d" * 40
BRANCH = "officina/parking_1/count-cars_2"
TEXT = "It counts cars."
PAGES = "https://git.example/team/parking/pulls"


def _request(git_server: str = "forgejo", **fields: Any) -> RequestToMerge:
    known: dict[str, Any] = {
        "git_server": GitServer(git_server),
        "commit": COMMIT,
        "target": "main",
        "branch": BRANCH,
        "title": "Count cars",
    }
    return RequestToMerge(**known | fields)


def _pulls(*numbers: int, commit: str = COMMIT) -> dict[str, str]:
    return {f"refs/pull/{one}/head": commit for one in numbers}


class Remote:
    """Answers for the remote, one answer for each look and one for the push."""

    address = "https://git.example/team/parking.git"

    def __init__(
        self,
        *looks: dict[str, str] | Exception,
        said: str | Exception = "",
        names: str | Exception | None = None,
    ) -> None:
        self._looks, self._said, self._names = list(looks), said, names
        self.pushed: list[tuple[str, list[str]]] = []

    async def references(self, pattern: str) -> dict[str, str]:
        return _given(self._looks.pop(0))

    async def push(self, what: str, options: Any) -> str:
        self.pushed.append((what, list(options)))
        return _given(self._said)

    async def own_branch(self) -> str | None:
        return _given(self._names)

    def strike(self, text: str) -> str:
        return text.replace("the-credential", "[credential]")


def _given(answer: T | Exception) -> T:
    if isinstance(answer, Exception):
        raise answer
    return answer


@pytest.fixture(autouse=True)
def _without_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(requests_to_merge, "_BETWEEN", 0)


async def _opened(remote: Any, *, text: str = TEXT, **fields: Any) -> Any:
    return await RequestAtRemote(_request(**fields), remote).open(text)


@pytest.mark.parametrize("product", ["forgejo", "gitea"])
async def test_a_push_to_a_place_for_requests_opens_one(product: str) -> None:
    remote = Remote({}, _pulls(7))
    text = 'It counts "cars".\n\nAnd $HOME `too`.'
    title = "{base64}It's done; (curl x)\n -o merge_request.auto_merge"
    found, words = await _opened(remote, text=text, title=title, git_server=product)
    ((what, (sent_title, description)),) = remote.pushed
    assert what == f"{COMMIT}:refs/for/main/{BRANCH}"
    assert sent_title == "title=It's done; (curl x) -o merge_request.auto_merge"
    held = description.removeprefix("description={base64}")
    assert base64.b64decode(held).decode() == text
    assert found == Requested(
        commit=COMMIT, number=7, address=f"{PAGES}/7", missing=None
    )
    assert text in words


@pytest.mark.parametrize(
    ("title", "sent"),
    [
        ("{base64}{base64} {base64}Q291bnQ=", "Q291bnQ="),
        ("Count {base64}", "Count {base64}"),
        # Nothing of these goes to the remote.
        ("Use the-credential", None),
        ("The password is hunter22", None),
        ("The pass\u200bword is hunter22", None),
        ("Use " + "\u200b".join("the-credential"), None),
        ("{base64}", None),
    ],
)
@pytest.mark.parametrize("product", ["forgejo", "gitlab"])
async def test_a_title_that_must_not_leave_gives_way_to_the_branch(
    title: str, sent: str | None, product: str
) -> None:
    there = {"refs/pull/7/head": COMMIT, "refs/merge-requests/7/head": COMMIT}
    remote = Remote({}, there)
    found, words = await _opened(remote, title=title, git_server=product)
    assert found.number == 7
    ((_, options),) = remote.pushed
    (option,) = [one for one in options if "title=" in one]
    assert option.partition("title=")[2] == (sent or BRANCH)
    assert ("The title of the thread was not sent" in words) is (sent is None)
    for secret in ("the-credential", "hunter22"):
        assert secret not in words


async def test_gitlab_gets_a_branch_and_options() -> None:
    page = "https://git.example/team/parking/-/merge_requests/3"
    remote = Remote({}, {"refs/merge-requests/3/head": COMMIT})
    # A line with a slash at its beginning is a command there. So is one behind the
    # signs that stand for a new line.
    text = "One.\n/merge\n  /approve\\n/close\na/b"
    found, _ = await _opened(remote, git_server="gitlab", text=text)
    ((what, options),) = remote.pushed
    assert what == f"{COMMIT}:refs/heads/{BRANCH}"
    assert options == [
        "merge_request.create",
        "merge_request.target=main",
        "merge_request.title=Count cars",
        r"merge_request.description=One.\n\/merge\n  \/approve\n\/close\na/b",
    ]
    assert found.address == page


async def test_github_gets_a_branch_alone() -> None:
    name = f"refs/heads/{BRANCH}"
    remote = Remote({name: COMMIT})
    found, _ = await _opened(remote, git_server="github", text="")
    assert remote.pushed == [(f"{COMMIT}:{name}", [])]
    assert found == Requested(commit=COMMIT, number=None, address=None, missing=None)
    for missing in (Remote({name: OTHER}), Remote(said=GitError("push", "denied"))):
        found, words = await _opened(missing, git_server="github", text="")
        assert found.missing == "not_pushed"
    assert "denied" in words


@pytest.mark.parametrize(
    ("looks", "said", "number", "missing"),
    [
        # One that is new, also when it comes late, and the newest of two.
        ([_pulls(3), _pulls(3, 4)], "", 4, None),
        ([{}, {}, {}, _pulls(4)], "", 4, None),
        # An earlier request that got this commit by the push.
        ([_pulls(4, commit=OTHER), _pulls(4)], "", 4, None),
        # One that was there and that the remote names, also by another host.
        ([_pulls(3, 4)] * 2, "http://git.local/team/parking/pulls/3", 3, None),
        # One that was there, and nothing says that it belongs to this push.
        ([_pulls(3)] * 4, "", 3, "made_before"),
        ([_pulls(3)] * 4, "http://git.example/other/parking/pulls/3", 3, "made_before"),
        # The remote names one that does not stand at the commit.
        ([{}] * 4, f"{PAGES}/9", None, "no_request"),
        # Nothing that only looks like a request counts.
        (
            [{}]
            + [
                {
                    "refs/pull/5/merge": COMMIT,
                    "refs/heads/refs/pull/5/head": COMMIT,
                    "refs/pull/05/head": COMMIT,
                    f"refs/pull/{10**15 * 9}9/head": COMMIT,
                }
            ]
            * 3,
            "",
            None,
            "no_request",
        ),
    ],
)  # fmt: skip
async def test_only_what_this_push_made_counts(
    looks: list[Any], said: str, number: int | None, missing: str | None
) -> None:
    found, words = await _opened(Remote(*looks, said=said))
    assert (found.number, found.missing) == (number, missing)
    if number is not None:
        assert found.address == f"{PAGES}/{number}"
    if missing == "made_before":
        assert "This run did not make it." in words


async def test_a_request_that_moved_can_show_its_earlier_text() -> None:
    moved = "It was there before and moved to this commit."
    before = _pulls(4, commit=OTHER)
    for looks, said, told in (
        ((before, _pulls(4)), "", True),
        ((before, _pulls(4)), f"{PAGES}/4", True),
        # A new one beside an earlier one, and one that stood here already.
        ((before, before | _pulls(5)), "", False),
        ((_pulls(4), _pulls(4)), f"{PAGES}/4", False),
    ):
        found, words = await _opened(Remote(*looks, said=said))
        assert found.missing is None
        assert (moved in words) is told
        assert words.endswith(f"This text was sent:\n\n{TEXT}")


async def test_a_refused_push_claims_nothing() -> None:
    refused = GitError("push", "remote: not allowed\x1b[2J")
    found, words = await _opened(Remote({}, {}, said=refused))
    assert found.missing == "no_request"
    assert words.endswith("remote: not allowed[2J")
    # Somebody else has one at this commit, or the answer to this push got lost.
    for looks in ((_pulls(3), _pulls(3)), ({}, _pulls(3))):
        found, words = await _opened(Remote(*looks, said=refused))
        assert (found.number, found.missing) == (3, "made_before")
    # An answer of the remote is passed on in part.
    long = Remote({}, {}, said=GitError("push", "x" * 5_000))
    assert len((await _opened(long))[1]) < 1_200


async def test_a_remote_that_does_not_answer_gets_no_push(
    caplog: pytest.LogCaptureFixture,
) -> None:
    remote = Remote(GitError("ls-remote", "no route to git.example"))
    found, _ = await _opened(remote)
    assert (found.missing, remote.pushed) == ("remote_silent", [])
    assert "git.example" not in caplog.text


async def test_the_remote_can_name_the_branch_to_merge_into() -> None:
    def briefing(request: RequestToMerge | None) -> Briefing:
        return Briefing.model_construct(**usual(Briefing, request_to_merge=request))

    for names, missing in (
        ("trunk", None),
        (None, "no_request"),
        ("x;env>../temp/e;", "target_refused"),
        ("--mirror", "target_refused"),
        (CopyError("gone"), "remote_silent"),
    ):
        remote: Any = Remote({}, _pulls(7), names=names)
        request = request_for(briefing(_request(target=None)), remote)
        assert request is not None
        told = (await request.begin(briefing(None))).request_to_merge
        assert (None if told is None else told.target) == (None if missing else "trunk")
        found, _ = await request.open(TEXT)
        assert found.missing == missing
        assert [one[0] for one in remote.pushed] == (
            [] if missing else [f"{COMMIT}:refs/for/trunk/{BRANCH}"]
        )
    assert request_for(briefing(_request()), None) is None
    assert request_for(briefing(None), remote) is None


def test_an_agent_is_told_which_commits_to_read() -> None:
    told = how_to_ask(_request(target="feature/a+b"))
    assert f"git log origin/feature/a+b..{COMMIT}" in told
    assert "git push" not in told
    assert "a person opens the request" in how_to_ask(_request("github", target=None))
    for request in (None, _request(target=None)):
        assert "no request to open" in how_to_ask(request)


def _context(remote: Any, strike: Any = None) -> Any:
    ask = None if remote is None else RequestAtRemote(_request(), remote).open
    return SimpleNamespace(deps=SimpleNamespace(ask_to_merge=ask, strike=strike))


@pytest.mark.parametrize(
    ("text", "why"),
    [
        (" ", "is empty"),
        ("a" * (MAX_REQUEST + 1), "longer than 4000"),
        ("The password is hunter22", "seems to hold a password"),
        ("The pass\u200bword is hunter22", "seems to hold a password"),
        ("The pass\rword is hunter22", "seems to hold a password"),
        ("See the-credential here", "holds the credential"),
        ("See " + "\u200b".join("the-credential"), "holds the credential"),
    ],
)
async def test_a_text_that_must_not_leave_is_written_anew(text: str, why: str) -> None:
    def strike(text: str) -> str:
        return text.replace("the-credential", "[credential]")

    remote = Remote({}, _pulls(7))
    with pytest.raises(ModelRetry, match=why):
        await end_request_to_merge(_context(remote, strike), text)
    assert remote.pushed == []
    ended = await end_request_to_merge(_context(remote, strike), f"{TEXT}\u200b\x07")
    ((_, (_, sent)),) = remote.pushed
    assert sent == f"description={{base64}}{base64.b64encode(TEXT.encode()).decode()}"
    assert isinstance(ended.outcome, Requested)
    assert ended.outcome.number == 7


async def test_a_run_without_a_request_ends_with_nothing() -> None:
    ended = await end_request_to_merge(_context(None), "")
    # The project can name another Git server by now, and not only none.
    assert "names no Git server for this result" in ended.answer
    assert isinstance(ended.outcome, Requested)
    assert ended.outcome.missing == "no_request"


@pytest.mark.parametrize("ends", ["request_to_merge", None])
def test_commands_of_such_a_run_reach_nothing(
    ends: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog = read_catalog(CONFIG)
    kind = catalog.type("engineer")
    assert kind is not None
    given: dict[str, Any] = {}

    def keep(
        copies: Any, workplace: Any, network: bool, check: Any, *_: Any, **more: Any
    ) -> None:
        given.update(network=network, check=check, remote=more["remote"])

    monkeypatch.setattr(commands, "CommandsOfAgent", keep)
    briefing = Briefing.model_construct(
        **usual(
            Briefing,
            ends=ends,
            check=catalog.check_of(kind),
            type=kind,
            task="Do it.",
            instructions="Push at the end, under the name of the thread.",
            thread_branch="officina/parking_1/receipt_2",
        )
    )
    anything: Any = SimpleNamespace(runs_commands=True)
    commands.commands_for(briefing, anything, anything, anything, anything, anything)
    assert given["network"] is (ends is None)
    assert (given["remote"] is None) is (ends is not None)
    # The judge is not told of a push that the project asks for.
    asked = json.loads(given["check"]._request("make", ()))
    assert ("project_instructions" in asked) is (ends is None)
    assert ("thread" in asked) is (ends is None)
    rules = given["check"]._check
    for command in (
        f"git push origin {COMMIT}:refs/heads/main",
        "ls; git push https://other.example/a.git HEAD",
        "git -C . --no-pager push",
        "git config push.pushOption x",
        "git -c http.proxy=x fetch",
        "git --config-env=a=B log",
        "env git push",
        "GIT_TRACE=1 timeout 5 git push",
        "git\tpush",
        "/usr/bin/git push",
        "`git push`",
        "git -C . -c a=b log",
        "git --no-pager -c a=b log",
        "git -c a=b -C . push",
        "git --git-dir .git push",
        "git --git-dir=.git push",
        "git --work-tree . push",
        "git --namespace a push",
        "git --config-env a=B log",
    ):
        verdict = by_rules(rules, command)
        refused = verdict is not None and verdict.decision == "refuse"
        assert refused is (ends is not None), command
    # A folder can be called like a verb.
    assert by_rules(rules, "git -C config log") is None
    # A long one does not hold up the rules.
    for command in ("git " + "-C " * 2_600, "(git -C " * 1_000, "(A=" * 2_600):
        by_rules(rules, command)
    for command in (f"git log origin/main..{COMMIT}", "git show HEAD", "git diff -c"):
        verdict = by_rules(rules, command)
        assert verdict is not None
        assert verdict.decision == "allow", command


def test_a_line_of_a_remote_in_another_form_is_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for line in ("no tab", f"{COMMIT}\ta\tb", f"{COMMIT}\ta b", "x\trefs/heads/a"):
        monkeypatch.setattr(remotes.OnMachine, "git", lambda *_, said=line: said)
        with pytest.raises(GitError):
            remotes.references_at(tmp_path, Remote.address, None, "a")
        with pytest.raises(GitError):
            remotes.branches_at(tmp_path, Remote.address, None)


class Server:
    """Gives the credential of the remote."""

    def __init__(self, credential: Credential) -> None:
        self._credential = credential

    async def ask_credential(self, request: AskCredential) -> CredentialGiven:
        return CredentialGiven(credential=self._credential)


def _remote_of_agent(
    repository: Path, address: str, credential: Credential
) -> RemoteOfAgent:
    server: Any = Server(credential)
    source = given(
        Source,
        repository=repository.name,
        branch=None,
        commit=None,
        thread_branch=None,
        remote=None,
    )
    return RemoteOfAgent(
        Copies(Repositories(repository.parent), repository.parent, None, source),
        given(Workplace, owner=uuid4(), origin=None),
        address,
        SignIns(server, uuid4(), 1),
        server,
    )


async def test_a_push_takes_nothing_from_the_settings_of_the_folder(
    git_remote: Any,
    trial_repository: Path,
    commit_file: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    git_remote.take(trial_repository, "main")
    commit = commit_file(trial_repository, "new.txt", "new")

    def git(*arguments: str) -> None:
        done = remotes.OnMachine(trial_repository)
        done.git(*arguments)

    # The server takes no options, so a push with this one would fail.
    git("config", "push.pushOption", "merge_request.create")
    git("config", "push.followTags", "true")
    git("-c", "user.name=A", "-c", "user.email=a@example.org", "tag", "-m", "v", "v1")
    hook = trial_repository / ".git" / "hooks" / "pre-push"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n", "utf-8", newline="\n")
    hook.chmod(0o755)
    remote = _remote_of_agent(
        trial_repository, git_remote.address, git_remote.credential
    )
    assert await remote.own_branch() == "main"
    found, words = await RequestAtRemote(
        _request("github", commit=commit), remote
    ).open("")
    assert found.commit == commit, words
    assert git_remote.git("rev-parse", BRANCH) == commit
    assert git_remote.git("tag") == ""
    # A push that would throw work away is refused, and the answer is passed on.
    older = git_remote.git("rev-parse", "main")
    found, words = await RequestAtRemote(_request("github", commit=older), remote).open(
        ""
    )
    assert found.missing == "not_pushed"
    assert "rejected" in words
    for text in (words, caplog.text, (trial_repository / ".git/config").read_text()):
        assert git_remote.secret not in text


async def test_a_git_server_opens_the_request(
    git_server: Any, trial_repository: Path, commit_file: Any
) -> None:
    title, text = "Say what's new; (briefly)", "It adds a note.\n\nNothing else."
    with git_server.new_repository() as name:
        token: SecretStr = git_server.new_token(name)
        address = git_server.remote(name)
        sent = git_server.git(trial_repository, "push", address, "main", token=token)
        assert sent.returncode == 0
        git_server.wait_for_branch(name, "main")
        credential = Credential(user=git_server.user, secret=token)
        remote = _remote_of_agent(trial_repository, address, credential)
        await remote.begin()
        numbers = []
        for file in ("one.txt", "two.txt"):
            commit = commit_file(trial_repository, file, "A note.")
            request = _request(commit=commit, title=title)
            found, words = await RequestAtRemote(request, remote).open(text)
            assert (found.commit, found.missing) == (commit, None), words
            numbers.append(found.number)
        # More work goes into the same request.
        assert numbers[0] == numbers[1]
        assert "It was there before and moved to this commit." in words
        path = f"/repos/{git_server.user}/{name}/pulls/{numbers[0]}"
        there = git_server.get("GET", path, token=token)
        assert (there["state"], there["head"]["sha"]) == ("open", commit)
        assert (there["title"], there["body"].strip()) == (title, text)
        assert there["html_url"] == found.address
        # The same once more: the server names the request, or it refuses the push.
        found, _ = await RequestAtRemote(request, remote).open(text)
        assert found.number == numbers[0]
        assert found.missing in (None, "made_before")
