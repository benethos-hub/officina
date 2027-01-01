"""The server answers what a worker asks in its turn."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID, uuid4

import pytest
from nats.aio.client import Client
from nats.errors import TimeoutError as NatsTimeoutError

from benethos_officina_common.messages import Refused, answer_from_bytes, to_bytes
from benethos_officina_common.messaging import subjects
from benethos_officina_common.messaging.files import (
    FILE_PART,
    LIST_ANSWER,
    READ_ANSWER,
    REPORT_ANSWER,
    SAVE_ANSWER,
    FilesListed,
    ListFiles,
    ReadPart,
    ReportFile,
    SavePart,
)
from benethos_officina_common.messaging.skills import LOAD_SKILL_ANSWER, LoadSkill
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import (
    ADD_STEP_ANSWER,
    BEGIN_TURN_ANSWER,
    READ_STEPS_ANSWER,
    AddStep,
    BeginTurn,
    Briefing,
    ReadSteps,
    Step,
    StepsPage,
    StepStored,
    Task,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.credentials import Credentials
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.tree import Tree
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.skills import SkillsOfAgents
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.intake.parts import PartsOfIntake
from benethos_officina_server.intake.requests import answer_requests
from given_messages import given

# A busy machine answers late. Nothing here is about how long an answer takes.
ANSWERS_WITHIN = 30


async def test_a_worker_begins_a_turn_and_stores_a_step(
    nats_client: Client,
    worker_client: Client,
    subject_prefix: str,
    turns: Turns,
    closing: Closing,
    results: Results,
    tree: Tree,
    messages: Messages,
    verdicts: Verdicts,
    console_requests: Console,
    memory: Memory,
    credentials: Credentials,
    agent_files: AgentFiles,
    skills: SkillsOfAgents,
    packs: RepositoryPacks,
    start: Callable[..., Awaitable[Task]],
) -> None:
    await answer_requests(
        nats_client,
        subject_prefix,
        PartsOfIntake(
            turns=turns,
            closing=closing,
            results=results,
            tree=tree,
            messages=messages,
            verdicts=verdicts,
            console=console_requests,
            memory=memory,
            credentials=credentials,
            files=agent_files,
            skills=skills,
            packs=packs,
        ),
    )
    task = await start()

    request = to_bytes(BeginTurn(id=uuid4(), task=task))
    message = await worker_client.request(
        subjects.begin_turn(subject_prefix), request, timeout=ANSWERS_WITHIN
    )
    briefing = answer_from_bytes(BEGIN_TURN_ANSWER, message.data)
    assert isinstance(briefing, Briefing)

    step = given(Step, number=1, message=b"\x00bytes")
    request = to_bytes(
        given(AddStep, agent_id=task.agent_id, turn=briefing.turn, step=step, takes=())
    )
    message = await worker_client.request(
        subjects.add_step(subject_prefix), request, timeout=ANSWERS_WITHIN
    )
    assert answer_from_bytes(ADD_STEP_ANSWER, message.data) == given(
        StepStored, messages=()
    )

    request = to_bytes(ReadSteps(agent_id=task.agent_id, after=0))
    message = await worker_client.request(
        subjects.read_steps(subject_prefix), request, timeout=ANSWERS_WITHIN
    )
    assert answer_from_bytes(READ_STEPS_ANSWER, message.data) == StepsPage(
        steps=(step,)
    )

    # Nothing here allows a skill.
    ask = to_bytes(LoadSkill(agent_id=task.agent_id, turn=briefing.turn, name="letter"))
    message = await worker_client.request(
        subjects.load_skill(subject_prefix), ask, timeout=ANSWERS_WITHIN
    )
    answer = answer_from_bytes(LOAD_SKILL_ANSWER, message.data)
    assert isinstance(answer, NotAllowed)

    # The largest part of a file fits into a message. The type names no such tool.
    asks = {"agent_id": task.agent_id, "turn": briefing.turn}
    named = {**asks, "name": "a.bin", "number": 1}
    part = given(
        SavePart, **named, file_id=uuid4(), size=FILE_PART, content=bytes(FILE_PART)
    )
    report = ReportFile(**asks, name="a.bin", version=1, size=1)
    for subject, asked, form in (
        (subjects.save_file, part, SAVE_ANSWER),
        (subjects.report_file, report, REPORT_ANSWER),
        (subjects.list_files, ListFiles(**asks), LIST_ANSWER),
        (subjects.read_file, ReadPart(**named, version=None), READ_ANSWER),
    ):
        message = await worker_client.request(
            subject(subject_prefix), to_bytes(asked), timeout=ANSWERS_WITHIN
        )
        answer = answer_from_bytes(form, message.data)
        if subject is subjects.list_files:
            # Any agent of a project is told what there is.
            assert isinstance(answer, FilesListed)
            continue
        assert answer == NotAllowed(
            reason="The type of this agent names no tool for that."
        )


@pytest.mark.parametrize(
    "subject",
    [
        subjects.begin_turn,
        subjects.give_turn_back,
        subjects.copy_closed,
        subjects.brought_in,
        subjects.add_step,
        subjects.read_steps,
        subjects.begin_anew,
        subjects.find_page,
        subjects.spawn_agent,
        subjects.send_message,
        subjects.ask_verdict,
        subjects.ask_console,
        subjects.ask_memory,
        subjects.ask_credential,
    ],
)
async def test_a_broken_request_is_refused_without_its_content(
    subject: Callable[[str], str],
    nats_client: Client,
    worker_client: Client,
    subject_prefix: str,
    turns: Turns,
    closing: Closing,
    results: Results,
    tree: Tree,
    messages: Messages,
    verdicts: Verdicts,
    console_requests: Console,
    memory: Memory,
    credentials: Credentials,
    agent_files: AgentFiles,
    skills: SkillsOfAgents,
    packs: RepositoryPacks,
) -> None:
    await answer_requests(
        nats_client,
        subject_prefix,
        PartsOfIntake(
            turns=turns,
            closing=closing,
            results=results,
            tree=tree,
            messages=messages,
            verdicts=verdicts,
            console=console_requests,
            memory=memory,
            credentials=credentials,
            files=agent_files,
            skills=skills,
            packs=packs,
        ),
    )
    message = await worker_client.request(
        subject(subject_prefix), b'{"private": 1}', timeout=ANSWERS_WITHIN
    )
    answer = answer_from_bytes(ADD_STEP_ANSWER, message.data)
    assert isinstance(answer, Refused)
    assert "private" not in answer.reason


async def test_a_failure_gives_no_answer_so_the_worker_asks_again(
    nats_client: Client,
    worker_client: Client,
    subject_prefix: str,
    live: Live,
    tasks: Tasks,
    catalog: Catalog,
    closing: Closing,
    results: Results,
    tree: Tree,
    messages: Messages,
    verdicts: Verdicts,
    console_requests: Console,
    memory: Memory,
    credentials: Credentials,
    agent_files: AgentFiles,
    skills: SkillsOfAgents,
    packs: RepositoryPacks,
    database: Database,
    caplog: pytest.LogCaptureFixture,
) -> None:
    class BrokenTurns(Turns):
        async def read_steps(self, request: ReadSteps) -> StepsPage:
            raise RuntimeError("private words")

    turns = BrokenTurns(
        database,
        live,
        tasks,
        catalog,
        confirm_within=30,
        max_requests=50,
        summaries=SummarySizes(),
    )
    await answer_requests(
        nats_client,
        subject_prefix,
        PartsOfIntake(
            turns=turns,
            closing=closing,
            results=results,
            tree=tree,
            messages=messages,
            verdicts=verdicts,
            console=console_requests,
            memory=memory,
            credentials=credentials,
            files=agent_files,
            skills=skills,
            packs=packs,
        ),
    )
    request = to_bytes(ReadSteps(agent_id=uuid4(), after=0))
    with caplog.at_level(logging.ERROR), pytest.raises(NatsTimeoutError):
        await worker_client.request(
            subjects.read_steps(subject_prefix), request, timeout=0.3
        )
    async with asyncio.timeout(ANSWERS_WITHIN):
        while "RuntimeError" not in caplog.text:
            await asyncio.sleep(0.01)
    # The error came from a class of the test. The last place of the project is this.
    assert (
        "RuntimeError in benethos_officina_server.intake.requests, line " in caplog.text
    )
    assert "private" not in caplog.text


@pytest.mark.parametrize("reply", ["{prefix}.events.a.b", "_INBOX_SERVER.a"])
async def test_a_worker_cannot_send_the_reply_elsewhere(
    reply: str,
    nats_client: Client,
    worker_client: Client,
    stream: str,
    subject_prefix: str,
    turns: Turns,
    closing: Closing,
    results: Results,
    tree: Tree,
    messages: Messages,
    verdicts: Verdicts,
    console_requests: Console,
    memory: Memory,
    credentials: Credentials,
    agent_files: AgentFiles,
    skills: SkillsOfAgents,
    packs: RepositoryPacks,
    start: Callable[..., Awaitable[Task]],
    stored_runs: StoredRuns,
) -> None:
    await answer_requests(
        nats_client,
        subject_prefix,
        PartsOfIntake(
            turns=turns,
            closing=closing,
            results=results,
            tree=tree,
            messages=messages,
            verdicts=verdicts,
            console=console_requests,
            memory=memory,
            credentials=credentials,
            files=agent_files,
            skills=skills,
            packs=packs,
        ),
    )
    first, second = await start(), await start()
    subject = subjects.begin_turn(subject_prefix)
    await worker_client.publish(
        subject,
        to_bytes(BeginTurn(id=uuid4(), task=first)),
        reply=reply.format(prefix=subject_prefix),
    )
    # The requests are answered in their order. Two turns begin meanwhile. That takes
    # longer when other tests run at the same time.
    begin = to_bytes(BeginTurn(id=uuid4(), task=second))
    await worker_client.request(subject, begin, timeout=ANSWERS_WITHIN)

    async def turn_of(run_id: UUID) -> int:
        (agent,) = await stored_runs.agents(run_id)
        return agent.turn

    assert (await turn_of(first.run_id), await turn_of(second.run_id)) == (0, 1)
    info = await nats_client.jetstream().stream_info(stream)
    assert info.state.messages == 0
