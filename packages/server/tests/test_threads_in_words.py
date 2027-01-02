"""What was said in a thread, told as Markdown."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.states import (
    Author,
    HeldFor,
    NoticeReason,
    ResultReason,
    ResultState,
    RunPurpose,
    RunState,
    ThreadState,
)
from benethos_officina_server.domain import times
from benethos_officina_server.domain.projects.thread_in_words import (
    about_run,
    about_thread,
    when,
)
from benethos_officina_server.shared.files import GivenFile, StoredFile
from benethos_officina_server.shared.messages import MessageOfRun
from benethos_officina_server.shared.notices import Notice
from benethos_officina_server.shared.projects import FromChat, Thread
from benethos_officina_server.shared.results import MadeRequest, StoredResult
from benethos_officina_server.shared.runs import Failure, RunOfThread
from benethos_officina_server.shared.users import Named

pytestmark = pytest.mark.usefixtures("in_utc")
AT = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
THEN = "2026-12-31 23:30 (UTC+00:00)"
ADA = Named(uuid4(), "Ada")
COMMIT = "a" * 40

THREAD = Thread(
    id=UUID(int=1),
    project_id=UUID(int=2),
    title="Count the fees",
    short="count-the-fees",
    state=ThreadState.OPEN,
    held_by=None,
    held_for=None,
    notice_runs=0,
    branch=None,
    result=None,
    opened_at=AT,
    opened_by_user=ADA,
)
RUN = RunOfThread(
    id=UUID(int=3),
    task="Count them.",
    state=RunState.FINISHED,
    thread_id=THREAD.id,
    place=1,
    start_branch=None,
    start_commit=None,
    remote_branch=None,
    remote_commit=None,
    branch=None,
    commit=None,
    summary=None,
    conversation=None,
    opened_at=AT,
    thread=THREAD.title,
    project_id=THREAD.project_id,
    project="parking",
    entered_by_user=ADA,
    answer=None,
    failure=None,
    began=True,
    messages_not_taken=(),
)


def test_the_head_of_a_thread_says_who_opened_it() -> None:
    assert about_thread(THREAD) == (
        "# Count the fees\n\n"
        "- Thread `count-the-fees`, open\n"
        f"- Opened by Ada on {THEN}\n"
    )
    by = replace(THREAD, opened_by=Author.COORDINATOR, opened_by_user=None)
    assert "- Opened by the coordinator on " in about_thread(by)


def test_the_head_of_a_thread_says_that_its_result_was_checked() -> None:
    checked = replace(THREAD, checked_at=AT, checked_in=RUN.id)
    line = f"- The coordinator checked its result on {THEN}\n"
    assert line in about_thread(checked)
    # A person confirmed it or not. That it was checked before is still true.
    assert line in about_thread(replace(checked, state=ThreadState.CLOSED))


def test_a_user_who_is_gone_is_a_person() -> None:
    for nobody in (Named(uuid4(), None), None):
        gone = replace(THREAD, opened_by_user=nobody)
        assert "- Opened by a person on " in about_thread(gone)


def test_the_head_of_a_thread_says_what_became_of_it() -> None:
    result = StoredResult(
        state=ResultState.BESIDE,
        taken=True,
        commit=COMMIT,
        start_branch="main",
        asked_at=AT,
        confirmed_by_user=ADA,
        reason=ResultReason.GAVE_UP,
        said="Both changed\n\n# the fees.",
        request_to_merge=MadeRequest(7, "https://git.example/7"),
    )
    thread = replace(
        THREAD,
        state=ThreadState.CLOSED,
        held_for=HeldFor.FAILURE,
        branch="officina/a",
        from_chat=FromChat(after_run=2, moved_at=AT),
        closed_by_user=ADA,
        result=result,
    )
    assert about_thread(thread).splitlines()[4:] == [
        f"- It was a chat up to run 2 and came into the project on {THEN}",
        "- Its next runs wait, since one failed or was stopped",
        "- Closed by Ada",
        "- Its branch: `officina/a`",
        f"- Its result was confirmed by Ada on {THEN}",
        "- What became of the result: beside",
        f"- The commit of the result: `{COMMIT}`",
        "- The request to merge: https://git.example/7",
        "- The reason: gave up",
        "- What the agent said about it: Both changed # the fees.",
    ]
    by_agent = replace(thread, result=replace(result, confirmed_by_user=None))
    assert "- Its result was confirmed by the coordinator" in about_thread(by_agent)
    unknown = about_thread(replace(thread, result=replace(result, taken=None)))
    assert "confirmed" not in unknown
    for taken, words in ((True, "not brought in"), (False, "not asked")):
        nowhere = replace(result, state=ResultState.NOT_ASKED, taken=taken)
        told = about_thread(replace(thread, result=nowhere))
        assert f"- What became of the result: {words}\n" in told


def test_a_run_is_told_with_its_texts_and_its_files() -> None:
    file = StoredFile(
        id=uuid4(),
        project_id=THREAD.project_id,
        name="fees.csv",
        size=1,
        run_id=RUN.id,
        version=2,
        saved_at=AT,
        thread_id=THREAD.id,
        thread=THREAD.title,
        place=1,
        by_coordinator=False,
    )
    given = GivenFile(id=uuid4(), name="old.csv", size=1, saved_at=AT, version=1)
    run = replace(
        RUN,
        task="Count them.\n\n## Answer\n\nNone.",
        answer="Seven.",
        files=(file,),
        attachments=(given,),
        start_branch="main",
        start_commit=COMMIT,
        remote_branch="origin/main",
        remote_commit="b" * 40,
        branch="officina/a",
        commit="c" * 40,
    )
    assert about_run(run, []) == (
        "\n## Run 1\n\n"
        f"- Entered by Ada on {THEN}\n"
        "- State: finished\n"
        f"- Started at the commit `{COMMIT}` on `main`\n"
        f"- The remote had `origin/main` at `{'b' * 40}` then\n"
        f"- Its work: the branch `officina/a` at `{'c' * 40}`\n\n"
        "Files that came with the task:\n\n- `old.csv`, version 1\n\n"
        # No text of somebody reads like a part of this file.
        "### Task\n\n> Count them.\n>\n> ## Answer\n>\n> None.\n\n"
        "### Answer\n\n> Seven.\n\n"
        "### Files that it saved\n\n- `fees.csv`, version 2\n"
    )


def test_a_run_that_failed_says_why() -> None:
    run = replace(
        RUN,
        state=RunState.FAILED,
        entered_by=Author.SERVER,
        entered_by_user=None,
        stopped_by_user=ADA,
        purpose=RunPurpose.REQUEST_TO_MERGE,
        failure=Failure("RunLimitError", "Too many\nrequests."),
    )
    told = about_run(run, [])
    assert f"- Entered by the server on {THEN}\n- State: failed\n" in told
    assert "- What it is for: request to merge\n- Stopped by Ada\n" in told
    assert told.endswith(
        "### Why it failed\n\nRunLimitError:\n\n> Too many\n> requests.\n"
    )


def test_messages_and_notices_stand_with_the_run_that_got_them() -> None:
    messages = [
        MessageOfRun(RUN.id, "And the\nold ones.", AT, "taken", ADA),
        MessageOfRun(RUN.id, "Faster.", AT, "returned", ADA),
        MessageOfRun(RUN.id, "Are you there?", AT, None, None),
    ]
    notice = Notice(
        run_id=RUN.id,
        thread_id=uuid4(),
        about=uuid4(),
        reason=NoticeReason.STAYED_OUT,
        text="Seven.",
        time=AT,
        thread="Fees",
        short="fees",
        opened_by=Author.PERSON,
        place=4,
    )
    told = about_run(replace(RUN, notices=(notice,)), messages)
    assert told.split("> Count them.\n\n")[1] == (
        "### What the server told it\n\n"
        f"- {THEN}, run 4 of the thread `fees`: stayed out\n\n  > Seven.\n\n"
        "### Messages to its agents\n\n"
        f"- {THEN}, Ada\n\n  > And the\n  > old ones.\n\n"
        f"- {THEN}, Ada. It came too late\n\n  > Faster.\n\n"
        f"- {THEN}, a person. It still waits\n\n  > Are you there?\n"
    )


def test_a_run_of_a_console_has_what_a_later_one_is_told() -> None:
    told = about_run(replace(RUN, summary="Counted."), [])
    assert told.endswith("### What a later run is told of it\n\n> Counted.\n")
    told = about_run(replace(RUN, folds_to=8, conversation="Fees so far."), [])
    assert "- It sums up the runs up to run 8\n" in told
    assert told.endswith(
        "### The conversation before it, summed up\n\n> Fees so far.\n"
    )


def test_a_time_names_its_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    far_east = timezone(timedelta(hours=5, minutes=30))
    monkeypatch.setattr(times, "of_this_machine", lambda at: at.astimezone(far_east))
    assert when(AT) == "2027-01-01 05:00 (UTC+05:30)"
