"""What happened in a run, told step by step as Markdown."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, get_args
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging import event_data
from benethos_officina_common.messaging import events as kinds
from benethos_officina_common.states import AgentState, RunState
from benethos_officina_common.texts import Text, cut_text
from benethos_officina_server.domain import times
from benethos_officina_server.domain.projects.steps_in_words import Steps
from benethos_officina_server.shared.runs import Agent, RunOfThread, StoredEvent
from benethos_officina_server.shared.users import Named
from benethos_officina_server.web.answers import event_sent
from given_messages import given

pytestmark = pytest.mark.usefixtures("in_utc")
AT = datetime(2026, 12, 31, 23, 59, 58, tzinfo=UTC)
ADA = Named(uuid4(), "Ada")
COMMIT = "a" * 40
USED = {"requests": 1, "input_tokens": 1, "output_tokens": 1}
TOKENS = {"input_tokens": 1, "output_tokens": 1}
RUN = RunOfThread(
    id=uuid4(),
    task="Count them.",
    state=RunState.FINISHED,
    thread_id=uuid4(),
    place=3,
    start_branch=None,
    start_commit=None,
    remote_branch=None,
    remote_commit=None,
    branch=None,
    commit=None,
    summary=None,
    conversation=None,
    opened_at=AT,
    thread="Count the fees",
    project_id=uuid4(),
    project="parking",
    answer=None,
    failure=None,
    began=True,
    messages_not_taken=(),
)


def _agent(name: str, parent: Agent | None = None) -> Agent:
    return Agent(
        id=uuid4(),
        run_id=RUN.id,
        parent_id=None if parent is None else parent.id,
        type=given(
            AgentType,
            name=name,
            description="a",
            instructions="a",
            model="small",
            tools=(),
            spawns=(),
        ),
        workflow=None,
        check=None,
        workplace=None,
        task="a",
        created_at=AT,
        state=AgentState.FINISHED,
        turn=1,
        turn_request=None,
        lost_turns=0,
        went_on=None,
        input_tokens=20,
        output_tokens=3,
        context_tokens=None,
        context_window=None,
        compacts_at=None,
        wish=None,
        wish_begun=False,
        question=None,
        branch=None,
        commit=None,
    )


READER = _agent("reader")
_KINDS = get_args(get_args(kinds.Event)[0])
_OF_DATA = {one.model_fields["data"].annotation: one for one in _KINDS}


class _Told:
    """Takes events in as an archive does, one second after the other."""

    def __init__(self, *agents: Agent) -> None:
        self._steps = Steps(RUN, agents or (READER,))
        self._count = 0

    def take(
        self,
        data: Any,
        kind: type | None = None,
        *,
        agent: UUID = READER.id,
        by: Named | None = None,
    ) -> None:
        self._count += 1
        event = (kind or _OF_DATA[type(data)])(
            id=uuid4(),
            run_id=RUN.id,
            agent_id=agent,
            turn=1,
            seq=self._count,
            time=AT + timedelta(seconds=self._count),
            data=data,
        )
        stored = StoredEvent(self._count, event, by)
        self._steps.add(stored, event_sent(stored).model_dump(mode="json")["data"])

    def steps(self) -> str:
        """Return what stands behind the head and the day."""
        return self._steps.ended().partition("\n## 2026-12-31\n\n")[2]

    def whole(self) -> str:
        return self._steps.ended()


def _called(tool: str, arguments: str, call_id: str = "a") -> event_data.ToolCalledData:
    text = cut_text(arguments)
    return event_data.ToolCalledData(call_id=call_id, tool=tool, arguments=text)


def _returned(
    result: str, call_id: str = "a", *, tool: str = "read_file", fails: bool = False
) -> event_data.ToolReturnedData:
    return event_data.ToolReturnedData(
        call_id=call_id, tool=tool, succeeded=not fails, result=cut_text(result)
    )


def _wrote(text: str) -> event_data.ModelRespondedData:
    return given(
        event_data.ModelRespondedData,
        text=cut_text(text),
        tools=(),
        tools_cut=False,
        cache_read_tokens=0,
        cache_write_tokens=0,
        thinking_tokens=0,
        **TOKENS,
    )


def _checked(
    stage: Any, verdict: Any, reason: str = ""
) -> event_data.CommandCheckedData:
    return event_data.CommandCheckedData(
        call_id="a", stage=stage, verdict=verdict, reason=cut_text(reason), **TOKENS
    )


def _finished(result: str) -> event_data.AgentFinishedData:
    return event_data.AgentFinishedData(result=cut_text(result), **USED)


def _compacted(summary: str) -> event_data.AgentCompactedData:
    return event_data.AgentCompactedData(
        context_tokens=9,
        asked_by="limit",
        keep=None,
        summary=cut_text(summary),
        messages=(),
        answers=(),
        points=(),
        skills=(),
        left_out=(),
        cache_read_tokens=0,
        **USED,
    )


_MESSAGE = event_data.PersonMessageData(id=uuid4(), text=cut_text("Use\neuros."))
_BRANCH = {"branch": "officina/a", "commit": COMMIT}
_LIMIT: Any = {"asked_by": "limit"}
# How each kind of event is told that stands for itself.
TOLD: dict[type, tuple[Any, str]] = {
    kinds.AgentStarted: (
        given(
            event_data.AgentStartedData,
            agent="reader",
            model="small",
            task=cut_text("Count them."),
            record=None,
        ),
        "started with the model small. Its task:\n\n  > Count them.",
    ),
    kinds.AgentWentOn: (
        event_data.AgentWentOnData(reason="worker_lost"),
        "went on after its worker was lost.",
    ),
    kinds.ModelResponded: (
        _wrote("I look.\n\nNow."),
        "wrote:\n\n  > I look.\n  >\n  > Now.",
    ),
    kinds.CommandChecked: (
        _checked("rules", "refuse", "It leaves\nthe folder."),
        "had its command refused by the rules: `It leaves the folder.`",
    ),
    kinds.BranchStored: (
        event_data.BranchStoredData(**_BRANCH, origin=None, thread=None),
        f"stored its work in the branch `officina/a` at `{COMMIT}`.",
    ),
    kinds.BranchLeft: (
        event_data.BranchLeftData(**_BRANCH, origin=None),
        "left out the branch `officina/a` of an agent below it.",
    ),
    kinds.BranchPushed: (
        event_data.BranchPushedData(**_BRANCH, call_id="a"),
        "pushed the branch `officina/a` to the remote.",
    ),
    kinds.CopyKept: (
        event_data.CopyKeptData(folder="copy-1"),
        "left its workplace at the worker, in the folder `copy-1`.",
    ),
    kinds.MessageTaken: (_MESSAGE, "got a message from Ada:\n\n  > Use\n  > euros."),
    kinds.MessageNotTaken: (
        _MESSAGE,
        "ended before a message from Ada came:\n\n  > Use\n  > euros.",
    ),
    kinds.AgentCompacted: (
        _compacted("Seven so far."),
        "goes on from a summary of its history:\n\n  > Seven so far.",
    ),
    kinds.CompactionFailed: (
        event_data.CompactionFailedData(
            reason=cut_text("Too long."), next_at=9, **_LIMIT
        ),
        "kept its whole history. It was not compacted:\n\n  > Too long.",
    ),
    kinds.CompactionNotDone: (
        event_data.CompactionNotDoneData(keep=None),
        "ended before its history was compacted.",
    ),
    kinds.AgentReminded: (
        event_data.AgentRemindedData(text=cut_text("Save a.md.")),
        "was reminded before it ended:\n\n  > Save a.md.",
    ),
    kinds.AgentPaused: (
        kinds.AgentPausedData(
            reason="provider_away",
            error="ModelServerError",
            message=cut_text("Away."),
        ),
        "paused with ModelServerError, since the provider of its model is away:"
        "\n\n  > Away.",
    ),
    kinds.AgentFinished: (_finished("Seven."), "finished:\n\n  > Seven."),
    kinds.AgentFailed: (
        event_data.AgentFailedData(
            error="RunLimitError", message=cut_text("Too many.")
        ),
        "failed with RunLimitError:\n\n  > Too many.",
    ),
}
# Another step says the same, or it says that something begins or waits.
SILENT: dict[type, Any] = {
    kinds.ModelRequested: given(event_data.ModelRequestedData, request=1),
    kinds.WebSearched: event_data.WebSearchedData(
        call_id="a", question=cut_text("a"), queries=(), pages=(), **TOKENS
    ),
    kinds.SkillLoadEnded: event_data.SkillLoadEndedData(
        call_id="a", skill="word", loaded=True, missing=None
    ),
    kinds.AgentWaits: event_data.AgentWaitsData(
        calls=(
            event_data.WaitingCall(call_id="a", tool="ask_above", waits_for="result"),
        )
    ),
}
# A call and its result are one step, and other tests say how it is told.
IN_PAIRS = {kinds.ToolCalled, kinds.ToolReturned}


def test_every_kind_of_event_is_told_or_left_out_on_purpose() -> None:
    assert {*TOLD, *SILENT, *IN_PAIRS} == set(_KINDS)


@pytest.mark.parametrize("kind", TOLD, ids=lambda one: one.__name__)
def test_how_an_event_is_told(kind: type) -> None:
    data, said = TOLD[kind]
    told = _Told()
    told.take(data, kind, by=ADA)
    assert told.steps() == f"- 23:59:59 **reader** {said}\n"


@pytest.mark.parametrize("kind", SILENT, ids=lambda one: one.__name__)
def test_an_event_that_says_nothing_new_is_left_out(kind: type) -> None:
    told = _Told()
    told.take(SILENT[kind], kind)
    assert told.whole().endswith("\n\nNothing has happened in it.\n")


@pytest.mark.parametrize(
    "data",
    [
        _wrote(" \n"),
        _checked("rules", "allow"),
        _checked("judge", "unsure", "Who knows?"),
        event_data.AgentWentOnData(reason="results"),
    ],
)
def test_what_goes_as_usual_is_left_out(data: Any) -> None:
    told = _Told()
    told.take(data)
    assert told.steps() == ""


def test_the_head_names_the_agents_and_what_they_used() -> None:
    first, second = _agent("helper", READER), _agent("helper", READER)
    told = _Told(READER, first, second)
    told.take(_wrote("Hello."), agent=second.id)
    # It was spawned after the agents were read.
    told.take(_wrote("I am new."), agent=uuid4())
    assert told.whole() == (
        "# Run 3 of Count the fees\n\n"
        "- State: finished\n"
        "- Entered on 2026-12-31 23:59 (UTC+00:00)\n"
        "- reader: finished, 20 tokens in and 3 out\n"
        "- helper 1, for reader: finished, 20 tokens in and 3 out\n"
        "- helper 2, for reader: finished, 20 tokens in and 3 out\n\n"
        "## 2026-12-31\n\n"
        "- 23:59:59 **helper 2** wrote:\n\n  > Hello.\n\n"
        "## 2027-01-01\n\n"
        "- 00:00:00 **an agent** wrote:\n\n  > I am new.\n"
    )


def test_a_result_stands_behind_its_call() -> None:
    told = _Told()
    told.take(_called("read_file", '{"path": "a.py"}', "a"))
    told.take(_called("run_command", '{"command": "echo `date`"}', "b"))
    told.take(_returned("2 failed\n1 passed", "b", tool="run_command", fails=True))
    told.take(_returned("x" * 200, "a"))
    told.take(_called("list_files", "", "c"))
    told.take(_returned("", "c", tool="list_files"))
    lines = told.whole().split("- 23:59:59 ")[1].splitlines()
    assert lines == [
        f'**reader** used read_file with `{{"path": "a.py"}}`. It gave `{"x" * 160}…`',
        "",
        "## 2027-01-01",
        "",
        '- 00:00:00 **reader** used run_command with `{"command": "echo \'date\'"}`.'
        " It failed: `2 failed 1 passed`",
        "- 00:00:03 **reader** used list_files. It gave nothing",
    ]


def test_a_call_without_a_result_says_so() -> None:
    told = _Told()
    told.take(_called("read_file", '{"path": "a.py"}'))
    assert told.steps() == (
        '- 23:59:59 **reader** used read_file with `{"path": "a.py"}`.\n\n'
        "  There is no result.\n"
    )
    # A result can belong to a call that nobody reported.
    alone = _Told()
    alone.take(_returned("1: x"))
    assert alone.steps() == "- 23:59:59 **reader** used read_file. It gave `1: x`\n"


def test_the_same_id_of_a_call_belongs_to_each_agent_for_itself() -> None:
    helper = _agent("helper", READER)
    told = _Told(READER, helper)
    told.take(_called("read_file", "one"))
    told.take(_called("read_file", "two"), agent=helper.id)
    told.take(_returned("2"), agent=helper.id)
    told.take(_returned("1"))
    assert "**reader** used read_file with `one`. It gave `1`" in told.whole()
    assert "**helper** used read_file with `two`. It gave `2`" in told.whole()


def test_a_question_and_its_answer_stand_as_a_whole() -> None:
    question = "Which year?\n" + "a" * 200
    told = _Told()
    asked = {"question": question, "tried": "The README."}
    told.take(_called("ask_above", json.dumps(asked)))
    told.take(_returned("2026.\nAll of it.", tool="ask_above"), by=ADA)
    assert told.steps() == (
        "- 23:59:59 **reader** asked:\n\n"
        f"  > Which year?\n  > {'a' * 200}\n  >\n  > What it tried: The README.\n\n"
        "  The answer of Ada:\n\n  > 2026.\n  > All of it.\n"
    )


def test_a_question_that_was_cut_stands_as_it_is() -> None:
    told = _Told()
    told.take(_called("ask_above", '{"question": "Which'))
    told.take(_returned("This one.", tool="ask_above"))
    assert '  > {"question": "Which\n\n  The answer:\n\n  > This one.' in told.steps()


def test_the_verdict_of_a_person_names_the_person() -> None:
    for verdict, did in (("allow", "allowed"), ("refuse", "refused")):
        told = _Told()
        told.take(_checked("person", verdict), by=ADA)
        assert told.steps() == f"- 23:59:59 **reader** had its command {did} by Ada.\n"


def test_an_agent_says_nothing_twice() -> None:
    told = _Told()
    told.take(_wrote("Seven."))
    told.take(_finished("Seven.\n"))
    assert told.whole().endswith("**reader** finished.\n")
    told = _Told()
    told.take(_wrote("Seven."))
    told.take(_compacted("Seven."))
    told.take(_finished("Eight."))
    assert "goes on from a summary of its history.\n" in told.whole()
    assert told.whole().endswith("**reader** finished:\n\n  > Eight.\n")
    # What another agent wrote is something else.
    helper = _agent("helper", READER)
    told = _Told(READER, helper)
    told.take(_wrote("Seven."))
    told.take(_finished("Seven."), agent=helper.id)
    assert told.whole().endswith("**helper** finished:\n\n  > Seven.\n")


def test_a_text_that_was_cut_says_so() -> None:
    told = _Told()
    told.take(event_data.AgentRemindedData(text=Text(text="Save", cut=True)))
    assert told.steps().endswith(
        "\n\n  > Save\n\n  (The end was cut off before it was stored.)\n"
    )


def test_the_days_and_the_times_are_those_of_the_machine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    far_east = timezone(timedelta(hours=9))
    monkeypatch.setattr(times, "of_this_machine", lambda at: at.astimezone(far_east))
    told = _Told()
    told.take(_wrote("Hello."))
    assert "\n## 2027-01-01\n\n- 08:59:59 **reader** wrote:" in told.whole()
