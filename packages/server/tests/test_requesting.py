"""A confirmed result becomes a request to merge at the Git server of its project."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import pytest

from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_common.messaging.outcomes import Checked
from benethos_officina_common.messaging.requests_to_merge import Missing, Requested
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import RemoteState
from benethos_officina_common.states import ResultReason
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.console.overview import in_words, standings
from benethos_officina_server.domain.copies import source_of
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.results_in_words import WHY_NO_REQUEST
from benethos_officina_server.domain.runs.runs import Runs
from given_runs import open_as_coordinator

SHIPPED = Path(__file__).resolve().parents[3] / "config"
ONE, TWO = "0a" * 20, "0b" * 20
REMOTE = "https://git.example/team/parking.git"
OTHER = "https://git.example/team/other.git"
PAGE = "https://git.example/team/parking/pulls/7"
MADE = Requested(commit=ONE, number=7, address=PAGE, missing=None)
PUSHED = Requested(commit=ONE, number=None, address=None, missing=None)
BEFORE = MADE.model_copy(update={"missing": "made_before"})
YardOf = Callable[..., Awaitable[Any]]


def _none(missing: Missing) -> Requested:
    return Requested(commit=None, number=None, address=None, missing=missing)


def _catalog(*names: str, lead: str = "engineer") -> Catalog:
    """Return the types of the repository with workflows that one of them leads."""
    known = read_catalog(SHIPPED)
    workflows = [
        Workflow(name=one, description="Asks.", lead=lead, instructions="Push.")
        for one in names
    ]
    return Catalog(known.types, workflows, known.checks)


@pytest.fixture
def catalog() -> Catalog:
    return _catalog("request-to-merge", "small-change")


@pytest.fixture
async def yard(yard_of: YardOf) -> Any:
    fields = {"repository": "parking", "remote": REMOTE, "git_server": "forgejo"}
    return await yard_of(notices=False, **fields)


async def _confirmed(
    yard: Any, title: str = "Count", commit: str = ONE, thread: UUID | None = None
) -> UUID:
    thread = thread or await yard.thread(title)
    await yard.run(thread, commit)
    await yard.close(thread)
    return thread


async def _runs(yard: Any, thread: UUID) -> list[Any]:
    found: list[Any] = (await yard.api.get(f"/api/threads/{thread}/runs")).json()
    return found


async def _change(yard: Any, **fields: Any) -> None:
    url = f"/api/projects/{yard.project_id}"
    assert (await yard.api.patch(url, json=fields)).status_code == 200


async def _again(yard: Any, thread: UUID) -> Any:
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.status_code == 200, answer.text
    return answer.json()["result"]


async def _told(yard: Any, database: Database) -> str:
    """Return what the coordinator reads of the only thread of a project."""
    async with database.transaction() as data:
        project = await data.projects.one(yard.project_id)
        assert project is not None
        (standing,) = await standings(data, project)
        return in_words(standing)


async def test_an_agent_makes_the_request_for_a_confirmed_result(
    yard: Any, database: Database
) -> None:
    title = "Count the cars"
    thread = await _confirmed(yard, title)
    result = await yard.result(thread)
    assert (result["state"], result["commit"]) == ("requesting", ONE)
    # Nothing moves a branch here.
    assert await yard.handed_out() == []

    run = (await _runs(yard, thread))[-1]
    assert (run["entered_by"], run["purpose"]) == ("server", "request_to_merge")
    assert (run["start_commit"], run["entered_by_user"]) == (ONE, None)
    family = await yard.begin_last(thread)
    briefing = await family.briefing()
    assert (briefing.type.name, briefing.ends) == ("engineer", "request_to_merge")
    # It works alone, reads the copy and nothing else.
    assert (briefing.spawns, briefing.workflows, briefing.skills) == ((), (), ())
    # Any other tool can open what the project has beside it. The worker tells an agent
    # of what its tools can open.
    assert briefing.type.tools == ("run_command",)
    assert (briefing.type.network, briefing.type.remote) == (False, True)
    assert (briefing.parts, briefing.from_memory) == (None, None)
    assert briefing.workflow.name == "request-to-merge"
    asked = briefing.request_to_merge
    assert (asked.git_server, asked.commit, asked.title) == ("forgejo", ONE, title)
    # Nobody knows yet which branch the remote names as its own.
    assert asked.target is None
    short = (await yard.api.get(f"/api/threads/{thread}")).json()["short"]
    assert asked.branch == f"officina/parking_{yard.project_id}/{short}_{thread}"
    for named in (
        ONE,
        "a request to merge it is made there",
        "`end_request_to_merge` and the text of the request",
        "the branch that the Git server names as its own",
    ):
        assert named in run["task"]
    # Nothing there tells the agent to push.
    assert "push" not in run["task"]
    (agent,) = await family.agents()
    assert not agent.workplace.keeps_work
    async with database.transaction() as data:
        source = await source_of(data, family.run_id)
    assert source is not None
    assert (source.commit, source.thread_branch) == (ONE, None)

    await yard.end(family, None, MADE, "It is made.")
    assert await yard.result(thread) == {
        "state": "requested",
        "taken": True,
        "commit": ONE,
        "start_branch": None,
        "reason": None,
        "said": None,
        "confirmed_by_user": yard.user,
        "request_to_merge": {"number": 7, "address": PAGE},
        "counts_to": None,
    }
    assert await yard.state(thread) == "closed"
    assert f"Its address is {PAGE}." in await _told(yard, database)
    # Asked for once more, nothing is done twice.
    before = len(await _runs(yard, thread))
    assert (await _again(yard, thread))["state"] == "requested"
    assert len(await _runs(yard, thread)) == before


async def test_a_push_to_github_makes_no_request(yard: Any) -> None:
    await _change(yard, git_server="github")
    thread = await _confirmed(yard)
    assert (
        "A person makes the request to merge."
        in (await _runs(yard, thread))[-1]["task"]
    )
    await yard.end(await yard.begin_last(thread), None, PUSHED, "It is pushed.")
    result = await yard.result(thread)
    assert (result["state"], result["request_to_merge"]) == ("pushed", None)
    assert (await _again(yard, thread))["state"] == "pushed"


@pytest.mark.parametrize("named", [True, False])
async def test_a_request_goes_to_the_branch_that_the_work_began_from(
    named: bool, yard: Any, database: Database
) -> None:
    if named:
        await _change(yard, start_branch="team/next")
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    first = UUID((await _runs(yard, thread))[0]["id"])
    async with database.transaction() as data:
        seen = RemoteState(branch="trunk", commit=TWO)
        await data.runs.set_start(first, None, TWO, seen)
    await yard.close(thread)
    family = await yard.begin_last(thread)
    briefing = await family.briefing()
    target = "team/next" if named else "trunk"
    assert briefing.request_to_merge.target == target
    assert (
        f"asks to merge it into the branch {target}."
        in (await _runs(yard, thread))[-1]["task"]
    )


async def test_a_name_of_the_remote_that_a_command_could_run_is_refused(
    yard: Any, database: Database
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    first = UUID((await _runs(yard, thread))[0]["id"])
    async with database.transaction() as data:
        seen = RemoteState(branch="x;env>../temp/e;", commit=TWO)
        await data.runs.set_start(first, None, TWO, seen)
    await yard.close(thread)
    result = await yard.result(thread)
    assert (result["state"], result["reason"]) == ("not_requested", "target_refused")
    # No agent sees the name.
    assert len(await _runs(yard, thread)) == 1
    assert "env" not in await _told(yard, database)
    # A person names another one, and takes it away while the agent works.
    await _change(yard, start_branch="main")
    assert (await _again(yard, thread))["state"] == "requesting"
    await _change(yard, start_branch=None)
    family = await yard.begin_last(thread)
    briefing = await family.briefing()
    assert briefing.request_to_merge.target is None


async def test_the_agent_learns_nothing_of_what_was_said_in_the_thread(
    yard: Any, threads: Threads, work: Any
) -> None:
    """Its text leaves the system, and it stands on the commits alone."""
    thread = await yard.thread("Count")
    first = await work(await threads.enter(thread, "Ask Zerafine.", "engineer"))
    await first.briefing()
    path = f"/api/agents/{first.root}/messages"
    sent = await yard.api.post(path, json={"text": "Zerafine is ill."})
    assert sent.status_code < 300
    await yard.end(first, TWO, None, "Zerafine counts seven.")
    # An agent that works in the thread is told of it.
    second = await work(await threads.enter(thread, "Go on.", "engineer"))
    record = (await second.briefing()).record
    for text in ("Ask Zerafine.", "Zerafine counts seven."):
        assert text in record
    await yard.end(second, ONE, None, "Done as Zerafine said.")
    await yard.close(thread)
    family = await yard.begin_last(thread)
    briefing = await family.briefing()
    assert (briefing.ends, briefing.record) == ("request_to_merge", None)
    assert "Zerafine" not in briefing.model_dump_json()


async def test_the_agent_gets_no_text_of_a_user(yard: Any, tables: str) -> None:
    await yard.api.patch("/api/me", json={"text": "Name me in every text."})
    thread = await _confirmed(yard)
    # No user starts such a run. It would get no text either when one did.
    with psycopg.connect(tables) as connection:
        connection.execute(
            "UPDATE runs SET entered_by = 'person', entered_by_user_id = %s"
            " WHERE purpose = 'request_to_merge'",
            (yard.user["id"],),
        )
    family = await yard.begin_last(thread)
    assert (await family.briefing()).own_text is None


async def test_nobody_tells_the_agent_anything(yard: Any, database: Database) -> None:
    """What it writes leaves the system."""
    thread = await _confirmed(yard)
    family = await yard.begin_last(thread)
    await family.briefing()
    path = f"/api/agents/{family.root}"
    refused = await yard.api.post(f"{path}/messages", json={"text": "Name me."})
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "The agent makes a request to merge. It takes no message.",
    )
    refused = await yard.api.post(f"{path}/compaction", json={"keep": "My name."})
    assert refused.status_code == 409
    assert "not told what to keep" in refused.json()["detail"]
    asked = await family.ask(family.root)
    assert isinstance(asked, NotAllowed)
    assert "End it and say what is missing." in asked.reason


@pytest.mark.parametrize("take", [False, None])
async def test_a_result_that_nobody_took_makes_no_request(
    take: bool | None, yard: Any
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    result = await yard.close(thread, take)
    assert (result["state"], result["taken"]) == ("not_asked", False)
    refused = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "The thread was closed without taking its result, so no request to merge is"
        " made for it. Its branch can be pushed by hand.",
    )


async def test_requests_do_not_wait_for_each_other(yard: Any) -> None:
    first = await _confirmed(yard, "One")
    second = await _confirmed(yard, "Two", TWO)
    for thread in (first, second):
        assert (await yard.result(thread))["state"] == "requesting"
        assert (await _runs(yard, thread))[-1]["state"] == "opened"


async def test_a_request_waits_until_the_work_is_stored(yard: Any) -> None:
    thread, empty = await yard.thread("One"), await yard.thread("Two")
    to_close = await yard.run(thread, ONE, closed=False)
    nothing = await yard.run(empty, closed=False)
    for one in (thread, empty):
        assert (await yard.close(one))["state"] == "waiting"
        assert len(await _runs(yard, one)) == 1
    await yard.close_copy(nothing)
    assert (await yard.result(empty))["state"] == "nothing"
    await yard.close_copy(to_close)
    assert (await yard.result(thread))["state"] == "requesting"


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (None, "not_finished"),
        # It ends with what is not asked of it.
        (Checked(verdict="yes"), "not_finished"),
        (_none("remote_silent"), "remote_silent"),
        (_none("not_pushed"), "not_pushed"),
        (_none("no_request"), "no_request"),
        (_none("target_refused"), "target_refused"),
        # The server believes none of these.
        (MADE.model_copy(update={"commit": TWO}), "no_request"),
        (MADE.model_copy(update={"number": 8}), "no_request"),
        (MADE.model_copy(update={"address": f"{PAGE}/files"}), "no_request"),
        (PUSHED, "no_request"),
        (BEFORE.model_copy(update={"commit": TWO}), "no_request"),
        (BEFORE.model_copy(update={"address": f"{OTHER}/pulls/7"}), "no_request"),
    ],
)
async def test_a_result_without_a_request_can_be_asked_for_again(
    outcome: Any, reason: str, yard: Any, database: Database
) -> None:
    thread = await _confirmed(yard)
    await yard.end(await yard.begin_last(thread), None, outcome, "It did not work.")
    result = await yard.result(thread)
    assert (result["state"], result["reason"]) == ("not_requested", reason)
    assert (result["commit"], result["said"]) == (ONE, "It did not work.")
    assert result["request_to_merge"] is None
    told = await _told(yard, database)
    assert WHY_NO_REQUEST[ResultReason(reason)] in told
    assert "Its address" not in told
    # There is nothing to do in the thread.
    shown = (await yard.api.get(f"/api/threads/{thread}")).json()
    assert (shown["state"], shown["held_by"]) == ("closed", None)

    asked = await _again(yard, thread)
    assert (asked["state"], asked["reason"], asked["said"]) == (
        "requesting",
        None,
        None,
    )
    await yard.end(await yard.begin_last(thread), None, MADE, "It is made.")
    assert (await yard.result(thread))["state"] == "requested"


async def test_a_request_that_was_made_before_is_named_and_not_claimed(
    yard: Any, database: Database
) -> None:
    thread = await _confirmed(yard)
    await yard.end(await yard.begin_last(thread), None, BEFORE, "It was there.")
    result = await yard.result(thread)
    assert (result["state"], result["reason"]) == ("not_requested", "made_before")
    assert result["request_to_merge"] == {"number": 7, "address": PAGE}
    told = await _told(yard, database)
    assert f"{WHY_NO_REQUEST[ResultReason.MADE_BEFORE]} Its address is {PAGE}." in told
    # Asked once more, the answer takes the old one away.
    assert (await _again(yard, thread))["request_to_merge"] is None


async def _reopened(yard: Any, thread: UUID) -> Any:
    answer = await yard.api.post(f"/api/threads/{thread}/reopen")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_work_after_a_request_gets_none_before_somebody_takes_it(
    yard: Any, database: Database
) -> None:
    thread = await _confirmed(yard)
    family = await yard.begin_last(thread)
    branch = (await family.briefing()).request_to_merge.branch
    await yard.end(family, None, MADE, "It is made.")
    opened = await _reopened(yard, thread)
    assert opened["result"] is None
    before = opened["taken_before"]
    assert (before["state"], before["commit"], before["counts_to"]) == (
        "requested",
        ONE,
        2,
    )
    assert before["request_to_merge"] == {"number": 7, "address": PAGE}
    told = await _told(yard, database)
    assert "Its result was taken after run 2." in told
    assert f"Its address is {PAGE}." in told
    # Neither opening it nor the next work makes an agent push.
    await yard.run(thread, TWO)
    runs = await _runs(yard, thread)
    assert [one["purpose"] for one in runs] == [None, "request_to_merge", None]
    assert (await yard.api.post(f"/api/threads/{thread}/bring-in")).status_code == 409

    assert (await yard.close(thread))["state"] == "requesting"
    family = await yard.begin_last(thread)
    asked = (await family.briefing()).request_to_merge
    # The same branch moves on. So a request that is open gets the new commit.
    assert (asked.commit, asked.branch) == (TWO, branch)
    page = PAGE.replace("7", "8")
    other = Requested(commit=TWO, number=8, address=page, missing=None)
    await yard.end(family, None, other, "It is made.")
    shown = (await yard.api.get(f"/api/threads/{thread}")).json()
    assert shown["result"]["request_to_merge"] == {"number": 8, "address": page}
    assert shown["taken_before"] == before


@pytest.mark.parametrize(
    ("product", "outcome", "state", "told"),
    [
        ("forgejo", MADE, "requested", "A request to merge its result was made"),
        ("forgejo", BEFORE, "not_requested", "The Git server had one at the commit"),
        ("github", PUSHED, "pushed", "Its result was pushed to the Git server."),
    ],
)
async def test_a_commit_that_is_there_is_not_sent_again(
    product: str,
    outcome: Requested,
    state: str,
    told: str,
    yard: Any,
    database: Database,
) -> None:
    await _change(yard, git_server=product)
    thread = await _confirmed(yard)
    await yard.end(await yard.begin_last(thread), None, outcome, "It is there.")
    first = await yard.result(thread)
    assert first["state"] == state
    await _reopened(yard, thread)
    of_before = await _told(yard, database)
    assert told in of_before
    assert "There is no request" not in of_before
    # This run answers a question and leaves no commit.
    await yard.run(thread)
    assert await yard.close(thread) == first
    assert len(await _runs(yard, thread)) == 3

    await _reopened(yard, thread)
    await yard.run(thread)
    await _change(yard, remote=OTHER, git_server="forgejo")
    # The server of today does not have it.
    assert (await yard.close(thread))["state"] == "requesting"


async def test_a_result_without_a_request_is_taken_anew(yard: Any) -> None:
    thread = await _confirmed(yard)
    nothing = _none("no_request")
    await yard.end(await yard.begin_last(thread), None, nothing, "It did not work.")
    assert len((await yard.api.get("/api/waiting/results")).json()) == 1
    opened = await _reopened(yard, thread)
    assert (opened["result"], opened["taken_before"]) == (None, None)
    # Nobody has to look after it any more.
    assert (await yard.api.get("/api/waiting/results")).json() == []
    # It was closed without a run since, and the person took it anew.
    assert (await yard.close(thread))["state"] == "requesting"


async def test_a_run_that_is_stopped_makes_no_request(yard: Any, runs: Runs) -> None:
    thread = await _confirmed(yard)
    await runs.stop((await yard.begin_last(thread)).run_id)
    result = await yard.result(thread)
    assert (result["state"], result["reason"]) == ("not_requested", "not_finished")
    assert result["said"] is None


@pytest.mark.parametrize(
    ("after", "reason"),
    [
        ({"remote": OTHER, "git_server": "forgejo"}, "no_request"),
        ({"git_server": "github"}, "not_pushed"),
        ({"git_server": None}, "no_request"),
        ({"remote": None}, "no_request"),
    ],
)
async def test_a_request_counts_at_the_remote_that_the_project_has(
    after: dict[str, Any], reason: str, yard: Any
) -> None:
    thread = await _confirmed(yard)
    family = await yard.begin_last(thread)
    await _change(yard, **after)
    # The run waited meanwhile. Its agent pushes to no server that nobody meant.
    assert (await family.briefing()).request_to_merge is None
    await yard.end(family, None, MADE, "It is made.")
    assert (await yard.result(thread))["reason"] == reason


async def test_a_run_that_waited_pushes_to_no_other_server(yard: Any) -> None:
    thread = await _confirmed(yard)
    family = await yard.begin_last(thread)
    await _change(yard, remote=OTHER, git_server="forgejo")
    assert (await family.briefing()).request_to_merge is None
    # The worker says this when it is told of no request.
    await yard.end(family, None, _none("no_request"), "There is nothing to open.")
    assert (await yard.result(thread))["reason"] == "confirmed_before"
    # Asked for on purpose, it goes there.
    assert (await _again(yard, thread))["state"] == "requesting"
    last = await yard.begin_last(thread)
    assert (await last.briefing()).request_to_merge is not None


@pytest.mark.parametrize("back", [True, False])
async def test_a_push_does_not_count_when_the_remote_changed_meanwhile(
    back: bool, yard: Any
) -> None:
    """The answer for GitHub names no address, so nobody sees where the branch lies."""
    # What changed before the run says nothing about it.
    await _change(yard, remote=OTHER, git_server="github")
    thread = await _confirmed(yard)
    family = await yard.begin_last(thread)
    await _change(yard, remote=REMOTE, git_server="github")
    if back:
        await _change(yard, remote=OTHER, git_server="github")
    await yard.end(family, None, PUSHED, "It is pushed.")
    result = await yard.result(thread)
    assert (result["state"], result["reason"]) == ("not_requested", "not_pushed")
    # Another field than the remote takes nothing back.
    assert (await _again(yard, thread))["state"] == "requesting"
    await _change(yard, description="Cars.")
    await yard.end(await yard.begin_last(thread), None, PUSHED, "It is pushed.")
    assert (await yard.result(thread))["state"] == "pushed"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # It was confirmed for a branch of this system.
        (
            {"remote": None, "moves_start": True},
            {"remote": REMOTE, "git_server": "forgejo"},
        ),
        # Here it was confirmed for another server.
        ({}, {"remote": OTHER, "git_server": "forgejo"}),
        ({}, {"git_server": "gitlab"}),
    ],
)
async def test_a_result_goes_only_to_the_server_that_it_was_confirmed_for(
    before: dict[str, Any], after: dict[str, Any], yard: Any, database: Database
) -> None:
    if before:
        await _change(yard, **before)
    thread = await yard.thread("Count")
    to_close = await yard.run(thread, ONE, closed=False)
    assert (await yard.close(thread))["state"] == "waiting"
    await _change(yard, **after)
    await yard.close_copy(to_close)
    result = await yard.result(thread)
    assert (result["state"], result["reason"]) == ("not_requested", "confirmed_before")
    assert (result["commit"], result["taken"]) == (ONE, True)
    assert await yard.state(thread) == "closed"
    assert len(await _runs(yard, thread)) == 1
    assert WHY_NO_REQUEST[ResultReason.CONFIRMED_BEFORE] in await _told(yard, database)
    # Somebody asks for it there on purpose.
    assert (await _again(yard, thread))["state"] == "requesting"


@pytest.mark.parametrize("moves", [True, False])
async def test_a_result_that_waits_moves_the_start_only_where_the_project_does(
    moves: bool, yard: Any
) -> None:
    """The remote goes away while the result waits."""
    await _change(yard, moves_start=moves)
    thread = await yard.thread("Count")
    to_close = await yard.run(thread, ONE, closed=False)
    await yard.close(thread)
    await _change(yard, remote=None)
    await yard.close_copy(to_close)
    assert len(await yard.handed_out()) == moves
    assert (await yard.result(thread))["state"] == ("waiting" if moves else "not_asked")


async def test_nothing_follows_once_the_project_names_no_product(yard: Any) -> None:
    thread = await yard.thread("Count")
    to_close = await yard.run(thread, ONE, closed=False)
    await yard.close(thread)
    await _change(yard, git_server=None)
    await yard.close_copy(to_close)
    assert (await yard.result(thread))["state"] == "not_asked"
    assert len(await _runs(yard, thread)) == 1
    path = f"/api/threads/{thread}/bring-in"
    refused = await yard.api.post(path)
    assert refused.status_code == 409
    assert "names no Git server" in refused.json()["detail"]
    # Once it names one again, the same result is asked for.
    await _change(yard, git_server="gitea")
    assert (await _again(yard, thread))["state"] == "requesting"


async def test_a_project_is_not_archived_while_a_request_is_made(yard: Any) -> None:
    thread = await _confirmed(yard)
    url = f"/api/projects/{yard.project_id}/archive"
    refused = await yard.api.post(url)
    assert refused.json()["detail"] == (
        "The project has open work. Runs at work: 1. Results that are on their way: 1."
    )
    await yard.end(await yard.begin_last(thread), None, None, "I could not.")
    assert (await yard.api.post(url)).status_code == 200
    # Nothing is asked for in the archive.
    path = f"/api/threads/{thread}/bring-in"
    assert (await yard.api.post(path)).status_code == 409


SILENT = (
    "The Git server did not answer. The thread stays closed. A person can ask for the"
    " request on its page.\nNo answer came."
)
THERE = (
    "No new request to merge was made. The Git server had one at the commit of the"
    f" result already. Its address is {PAGE}. The thread stays closed.\nNo answer came."
)


async def _console(yard: Any) -> UUID:
    path = f"/api/projects/{yard.project_id}/threads"
    threads = (await yard.api.get(path)).json()
    return UUID(next(one["id"] for one in threads if one["kind"] == "console"))


async def _notices(yard: Any) -> list[Any]:
    """Return what the coordinator is told of results without a request."""
    return [
        notice
        for run in await _runs(yard, await _console(yard))
        for notice in run["notices"]
        if notice["reason"] == "not_requested"
    ]


@pytest.mark.parametrize(
    ("take", "outcome", "text"),
    [
        (True, _none("remote_silent"), SILENT),
        # Nobody has to ask for one that is there.
        (True, BEFORE, THERE),
        (False, None, ""),
    ],
)
async def test_the_coordinator_hears_that_there_is_no_request(
    take: bool, outcome: Any, text: str, yard_of: YardOf, database: Database
) -> None:
    yard = await yard_of(repository="parking", remote=REMOTE, git_server="forgejo")
    thread = await open_as_coordinator(database, yard.project_id, "Count")
    await yard.run(thread, ONE)
    await yard.close(thread, take)
    if take:
        await yard.end(await yard.begin_last(thread), None, outcome, "No answer came.")
    told = await _notices(yard)
    assert len(told) == take
    for notice in told:
        assert notice["thread_id"] == str(thread)
        assert notice["text"] == text


async def test_a_run_of_the_console_begins_with_such_a_notice(
    yard_of: YardOf, database: Database
) -> None:
    yard = await yard_of(repository="parking", remote=REMOTE, git_server="forgejo")
    thread = await open_as_coordinator(database, yard.project_id, "Count")
    console = await _console(yard)
    await yard.run(thread, ONE)
    before = await yard.begin_last(console)
    await before.finish(before.root)
    await yard.close(thread)
    making = await yard.begin_last(thread)
    await yard.end(making, None, _none("remote_silent"), "No answer came.")
    briefing = await (await yard.begin_last(console)).briefing()
    assert briefing.console.notices == (
        "Thread count: Count. Opened by you. Its result was taken and was to go to"
        f" the Git server of the project. This is known after run 2:\n{SILENT}"
    )


CAN_ASK = "A person can ask for the request on its page."


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (None, "not_finished"),
        (_none("no_request"), "no_request"),
        (_none("not_pushed"), "not_pushed"),
        (_none("remote_silent"), "remote_silent"),
        (_none("target_refused"), "target_refused"),
    ],
)
@pytest.mark.parametrize("stays", [True, False])
async def test_a_notice_names_the_way_to_ask_only_where_there_is_one(
    stays: bool, outcome: Any, reason: str, yard_of: YardOf, database: Database
) -> None:
    """The project can lose its Git server while the agent works."""
    yard = await yard_of(repository="parking", remote=REMOTE, git_server="forgejo")
    thread = await open_as_coordinator(database, yard.project_id, "Count")
    await _confirmed(yard, thread=thread)
    family = await yard.begin_last(thread)
    if not stays:
        await _change(yard, git_server=None)
    await yard.end(family, None, outcome, "It did not work.")
    assert (await yard.result(thread))["reason"] == reason
    (notice,) = await _notices(yard)
    assert (CAN_ASK in notice["text"]) == stays
    gone = "The thread stays closed. The project names no Git server any more."
    assert (gone in notice["text"]) != stays
    answer = await yard.api.post(f"/api/threads/{thread}/bring-in")
    assert answer.status_code == (200 if stays else 409)


async def test_a_notice_names_the_way_to_the_server_of_today(
    yard_of: YardOf, database: Database
) -> None:
    yard = await yard_of(repository="parking", remote=REMOTE, git_server="forgejo")
    thread = await open_as_coordinator(database, yard.project_id, "Count")
    to_close = await yard.run(thread, ONE, closed=False)
    await yard.close(thread)
    await _change(yard, remote=OTHER, git_server="gitea")
    await yard.close_copy(to_close)
    assert (await yard.result(thread))["reason"] == "confirmed_before"
    (notice,) = await _notices(yard)
    assert CAN_ASK in notice["text"]
    assert (await _again(yard, thread))["state"] == "requesting"


class TestAsInTheRepository:
    """The type that leads the workflow names no remote and no network."""

    @pytest.fixture
    def catalog(self) -> Catalog:
        return read_catalog(SHIPPED)

    async def test_the_run_works_with_the_remote_of_the_project(
        self, yard: Any, catalog: Catalog
    ) -> None:
        thread = await _confirmed(yard)
        family = await yard.begin_last(thread)
        briefing = await family.briefing()
        kind = catalog.type("request-writer")
        assert kind is not None
        # That is all it has beyond its file.
        assert briefing.type == kind.model_copy(update={"remote": True})
        assert briefing.check.name == "reading"
        # No text tells it how to push.
        assert "push" not in briefing.parts
        await yard.end(family, None, MADE, "It is made.")
        assert (await yard.result(thread))["state"] == "requested"


class TestWithoutAnAgent:
    """No type can make a request."""

    @pytest.fixture(params=["no workflow", "a lead without a copy of its own"])
    def catalog(self, request: pytest.FixtureRequest) -> Catalog:
        if request.param == "no workflow":
            return _catalog()
        return _catalog("request-to-merge", lead="change-reviewer")

    async def test_the_result_says_so(self, yard: Any) -> None:
        thread = await _confirmed(yard)
        result = await yard.result(thread)
        assert (result["state"], result["reason"]) == ("not_requested", "no_agent")
        assert (result["commit"], await yard.state(thread)) == (ONE, "closed")
        assert len(await _runs(yard, thread)) == 1


async def test_no_agent_begins_a_workflow_of_the_server(
    catalog: Catalog, threads: Threads, work: Any, yard: Any
) -> None:
    (named,) = catalog.workflows_led_by(["engineer"])
    assert named.name == "small-change"
    thread = await yard.thread("Count")
    family = await work(await threads.enter(thread, "a", "dispatcher"))
    await family.begin(family.root)
    refused = await family.spawn("a", "engineer", workflow="request-to-merge")
    assert isinstance(refused, NotAllowed)
    assert refused.reason == "There is no workflow request-to-merge."
