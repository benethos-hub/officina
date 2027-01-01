"""Work through one turn of an agent.

A step is stored and its event reported before the next one starts. So
another worker can go on after the last stored step.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace

from pydantic_ai import (
    Agent,
    AgentRun,
    CallToolsNode,
    DeferredToolRequests,
    DeferredToolResults,
    ToolApproved,
    ToolDenied,
)
from pydantic_ai.exceptions import (
    ModelContextWindowExceededError,
    OutputTokenLimitExceeded,
)
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    OutputToolResultEvent,
    UserContent,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.usage import RunUsage, UsageLimits
from pydantic_graph import End

from benethos_officina_common.messaging.event_data import (
    AgentFailedData,
    AgentFinishedData,
    AgentRemindedData,
    AgentStartedData,
    AgentWentOnData,
    ModelRequestedData,
)
from benethos_officina_common.messaging.events import (
    AgentFailed,
    AgentFinished,
    AgentPaused,
    AgentReminded,
    AgentStarted,
    AgentWaits,
    AgentWentOn,
    BranchLeft,
    BranchStored,
    CommandChecked,
    MessageTaken,
    ModelRequested,
    ModelResponded,
    ToolReturned,
)
from benethos_officina_common.messaging.pauses import AgentPausedData
from benethos_officina_common.messaging.tree import CallResults
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.texts import cut_name, cut_text
from benethos_officina_worker.models import sees
from benethos_officina_worker.shared.errors import ServerConnectionError, TurnOverError
from benethos_officina_worker.tools.calls import given_id, in_words
from benethos_officina_worker.tools.ending import Ended
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.tools.ways_to_end import (
    Output,
    ends_with,
    ends_with_text,
)
from benethos_officina_worker.turns.agent import (
    RunnableAgent,
    first_prompt,
    tell_of_repository,
)
from benethos_officina_worker.turns.beginning import AskBeginning
from benethos_officina_worker.turns.compacting import Compacting
from benethos_officina_worker.turns.conversation import (
    Conversation,
    instructions_noted_in,
)
from benethos_officina_worker.turns.failures import name_of, told_of
from benethos_officina_worker.turns.known import reminder_in
from benethos_officina_worker.turns.pictures import with_pictures, with_those_given
from benethos_officina_worker.turns.reporting import (
    Reporter,
    decided,
    report_tool,
    responded,
    returned_later,
    waits,
    written,
)
from benethos_officina_worker.turns.results import can_be_reminded, reminder
from benethos_officina_worker.turns.talk import as_messages
from benethos_officina_worker.turns.trouble import pause_reason
from benethos_officina_worker.turns.whole import refuse_cut
from benethos_officina_worker.turns.workplace import PlaceOfAgent

BuildAgent = Callable[[Briefing], RunnableAgent]


async def work_turn(
    build: BuildAgent,
    briefing: Briefing,
    conversation: Conversation,
    workplace: PlaceOfAgent,
    reporter: Reporter,
    attachments: str | None = None,
    begin_anew: AskBeginning | None = None,
) -> None:
    """Let an agent go on from its last stored step until its turn ends.

    ``attachments`` is what it is told of what persons gave its project, when it begins.
    ``begin_anew`` says what it begins with after its history was compacted. Without it
    that never happens.
    It ends with a result, with a failure, with calls that wait or with a pause.
    ``ServerConnectionError`` and ``TurnOverError`` mean that the turn did
    not end here.
    """
    await _report_begin(briefing, attachments, reporter)
    try:
        # A worker can be lost between the last answer and the last event.
        # The model is then not asked again.
        _refuse_cut(conversation)
        last = conversation.last_answer
        had_ended = last is not None and ends_with(last, briefing)
        closed = await workplace.was_closed(had_ended=had_ended)
        if closed:
            # It was at its end, and a message that waits comes too late.
            conversation.leave_messages()
        output: Output | None = None
        if ends_with_text(briefing):
            output = conversation.result
        if output is None:
            try:
                around = await workplace.open(closed=closed)
                agent = build(briefing)
                tell_of_repository(agent, around)
                await _take_up(agent, conversation, around)
                begins_with: str | list[UserContent] = ""
                if not conversation.messages:
                    repository = around.from_repository
                    text = first_prompt(briefing, attachments, repository)
                    begins_with = await with_those_given(text, briefing, around)
                compacting = Compacting(
                    agent,
                    briefing.type.tools,
                    conversation,
                    around,
                    reporter,
                    begin_anew,
                    as_messages(briefing.talk),
                )
                output = await _run(
                    agent,
                    briefing,
                    begins_with,
                    conversation,
                    around,
                    reporter,
                    compacting,
                )
            finally:
                await workplace.close()
    except (ServerConnectionError, TurnOverError):
        raise
    except Exception as error:
        await _report_trouble(error, conversation, reporter)
        return
    if isinstance(output, DeferredToolRequests):
        await reporter.add(AgentWaits, waits(output))
        return
    # The agent above finds the branch when it gets the result. The copy goes
    # last, so a worker that is lost on the way leaves something to go on with.
    branch = await workplace.store_work()
    if branch is not None:
        await reporter.add(BranchStored, branch)
    for left in await workplace.store_from_below():
        await reporter.add(BranchLeft, left)
    await workplace.leave()
    known = conversation.known
    finished = AgentFinishedData(
        result=cut_text(output.answer if isinstance(output, Ended) else output),
        requests=known.requests,
        input_tokens=known.input_tokens,
        output_tokens=known.output_tokens,
        outcome=output.outcome if isinstance(output, Ended) else None,
    )
    await reporter.add(AgentFinished, finished)


def _refuse_cut(conversation: Conversation) -> None:
    """Raise when the last answer calls no tool and is not whole."""
    if conversation.has_answered:
        refuse_cut(conversation.responses[-1])


async def _report_trouble(
    error: Exception, conversation: Conversation, reporter: Reporter
) -> None:
    """Report a pause when the request can be answered later, and a failure else."""
    failure, reason = _failure(error, conversation), pause_reason(error)
    if reason is None:
        await reporter.add(AgentFailed, failure)
        return
    # The server says when the agent goes on.
    paused = AgentPausedData(
        reason=reason, error=failure.error, message=failure.message
    )
    await reporter.add(AgentPaused, paused)


def _failure(error: Exception, conversation: Conversation) -> AgentFailedData:
    message = told_of(error)
    if isinstance(error, OutputTokenLimitExceeded) and conversation.responses:
        tokens = conversation.responses[-1].usage.output_tokens
        message = (
            f"The answer of the model was cut off after {tokens} tokens, because it"
            " reached the largest output. The thinking counts into it. The settings of"
            " the worker can name another limit as max_output in the entry of the"
            " model. Without one the limit is that of the framework or the provider."
        )
    return AgentFailedData(error=cut_name(name_of(error)), message=cut_text(message))


async def _report_begin(
    briefing: Briefing, attachments: str | None, reporter: Reporter
) -> None:
    if briefing.went_on is not None:
        await reporter.add(AgentWentOn, AgentWentOnData(reason=briefing.went_on))
        return
    record = briefing.record
    if briefing.console is not None:
        record = briefing.console.conversation
    memory = briefing.from_memory
    started = AgentStartedData(
        agent=briefing.type.name,
        model=briefing.type.model,
        task=cut_text(briefing.task),
        record=None if record is None else cut_text(record),
        from_memory=None if memory is None else cut_text(memory),
        attachments=None if attachments is None else cut_text(attachments),
    )
    await reporter.add(AgentStarted, started)


async def _take_up(
    agent: RunnableAgent, conversation: Conversation, around: Surroundings
) -> None:
    """Go on with what the agent knows from its earlier turns.

    The model sees the pictures again. A step holds none of them.
    """
    around.versions.update(conversation.known.versions)
    around.pictures.sees = isinstance(agent.model, Model) and sees(agent.model)
    conversation.messages = await with_pictures(conversation.messages, around)


async def _run(
    agent: RunnableAgent,
    briefing: Briefing,
    begins_with: str | list[UserContent],
    conversation: Conversation,
    surroundings: Surroundings,
    reporter: Reporter,
    compacting: Compacting,
) -> Output:
    """Let an agent go on until its turn ends, over every new beginning."""
    if conversation.has_answered and conversation.prompts:
        # A person wrote something after the last answer, and the worker was lost.
        await _next_request(ModelRequest(parts=[]), conversation, reporter)
    usage = RunUsage()
    while True:
        output = await _go_on(
            agent,
            briefing,
            begins_with,
            conversation,
            surroundings,
            reporter,
            compacting,
            usage,
        )
        if output is not None:
            return output


async def _go_on(
    agent: RunnableAgent,
    briefing: Briefing,
    begins_with: str | list[UserContent],
    conversation: Conversation,
    surroundings: Surroundings,
    reporter: Reporter,
    compacting: Compacting,
    usage: RunUsage,
) -> Output | None:
    """Let an agent go on. Return ``None`` when its history begins anew."""
    # The run of the library changes the parts of the last request, and a part that
    # is in the history here counts as stored.
    before = [_copied(one) for one in conversation.messages]
    surroundings.tree.step = conversation.last_response
    results = await _results_for(conversation, briefing.results, reporter)
    async with agent.iter(
        None if before else begins_with,
        # The talk of a chat is no step of this agent. It stands in front of them.
        message_history=[*as_messages(briefing.talk), *before] or None,
        deferred_tool_results=results,
        deps=surroundings,
        usage_limits=UsageLimits(request_limit=briefing.max_requests),
        # The requests of a compaction do not count into it.
        usage=usage,
    ) as run:
        node = run.next_node
        while not isinstance(node, End):
            if Agent.is_model_request_node(node):
                # What a call that would have ended the run returned stands in a
                # request of its own when a person wrote something.
                await _store_last_request(run.all_messages(), conversation)
                # The agent was about to end, and now it hears of what is left. The
                # answer that it gave can be its result, so it stays in view.
                would_end = conversation.has_answered
                node.request = await _next_request(node.request, conversation, reporter)
                if not would_end and await compacting.when_due():
                    return None
                number = conversation.requests + 1
                data = ModelRequestedData(request=number, purpose=None)
                await reporter.add(ModelRequested, data)
                try:
                    node = await run.next(node)
                except ModelContextWindowExceededError:
                    if await compacting.after_refusal():
                        return None
                    raise
                if Agent.is_call_tools_node(node):
                    told = instructions_noted_in(run.all_messages())
                    await conversation.add_answer(node.model_response, told)
                    surroundings.tree.step = conversation.last_response
                    answered = responded(
                        node.model_response, compacting.window, compacting.next_size
                    )
                    await reporter.add(ModelResponded, answered)
                    _refuse_cut(conversation)
            elif Agent.is_call_tools_node(node):
                if await _use_tools(run, node, conversation, reporter, results):
                    # The agent would end. It goes on when there is something to say.
                    run.enqueue(
                        *await _to_say(
                            briefing, conversation, surroundings, usage.requests
                        )
                    )
                node = await run.next(node)
            else:
                node = await run.next(node)
        output = node.data.output
        # The results that came before the agent waits are in no request yet. Those
        # beside a call that ended the run are not stored. A worker that goes on from
        # there makes the call again and has the result again.
        if isinstance(output, DeferredToolRequests):
            await _store_last_request(run.all_messages(), conversation)
    return output


async def _use_tools(
    run: AgentRun[Surroundings, Output],
    node: CallToolsNode[Surroundings, Output],
    conversation: Conversation,
    reporter: Reporter,
    results: DeferredToolResults | None,
) -> bool:
    """Report each call of an answer and its result. Say whether the agent would end.

    ``results`` came with the turn. What is known of them was reported already.
    """
    given, decided_on = set[str](), set[str]()
    if results is not None:
        given, decided_on = set(results.calls), set(results.approvals)
    ends = conversation.has_answered
    async with node.stream(run.ctx) as steps:
        async for step in steps:
            # A tool starts when the next step is asked for.
            await report_tool(step, reporter, given, decided_on)
            ends |= _is_result(step)
    return ends


async def _to_say(
    briefing: Briefing,
    conversation: Conversation,
    surroundings: Surroundings,
    requests: int,
) -> list[UserPromptPart]:
    """Return what an agent hears before it ends.

    It is what persons wrote, or else the one reminder: of branches from below that it
    did not merge, of files that would not last and of points that it did not decide on.
    """
    if conversation.prompts:
        return conversation.prompts
    known = conversation.known
    if not can_be_reminded(briefing, known, requests):
        return []
    points = ""
    folds = briefing.console is not None and briefing.console.folds
    if "take_in_point" in briefing.type.tools and not folds:
        points = await surroundings.tree.undecided()
    branches: list[str] = []
    if briefing.spawns and surroundings.not_merged is not None:
        branches = await asyncio.to_thread(surroundings.not_merged)
    text = await asyncio.to_thread(
        reminder,
        briefing,
        surroundings.works_in,
        known,
        requests,
        points,
        branches,
    )
    return [] if text is None else [UserPromptPart(text)]


async def _store_last_request(
    messages: list[ModelMessage], conversation: Conversation
) -> None:
    """Store what the last message holds when it is a request and not stored yet."""
    if messages and isinstance(messages[-1], ModelRequest):
        await conversation.add_request(messages[-1])


def _copied(message: ModelMessage) -> ModelMessage:
    if isinstance(message, ModelRequest):
        return replace(message, parts=list(message.parts))
    return message


def _is_result(step: object) -> bool:
    """Say whether a call gave the result of the agent."""
    return isinstance(step, OutputToolResultEvent) and step.part.outcome == "success"


async def _next_request(
    request: ModelRequest, conversation: Conversation, reporter: Reporter
) -> ModelRequest:
    """Store the next request with what persons wrote, and return it."""
    text = None if conversation.was_reminded else reminder_in(request)
    request, taken = await conversation.add_next_request(request)
    if text is not None:
        await reporter.add(AgentReminded, AgentRemindedData(text=cut_text(text)))
    for message in taken:
        await reporter.add(MessageTaken, written(message))
    return request


async def _results_for(
    conversation: Conversation, given: CallResults | None, reporter: Reporter
) -> DeferredToolResults | None:
    """Match the results from the briefing with the calls that wait for them.

    A turn can begin with results that an earlier one has stored, or with a
    call whose own result was lost with its worker. The calls without a
    result are then made again.
    """
    open_calls = conversation.open_calls
    if given is None or given.step != conversation.last_response or not open_calls:
        return None
    by_id = {result.call_id: result for result in given.results}
    if any(given_id(call.tool_call_id) not in by_id for call in open_calls):
        return None
    results = DeferredToolResults()
    for call in open_calls:
        result = by_id[given_id(call.tool_call_id)]
        if result.outcome in {"allowed", "refused"}:
            allowed = result.outcome == "allowed"
            results.approvals[call.tool_call_id] = (
                ToolApproved() if allowed else ToolDenied(in_words(result))
            )
            await reporter.add(CommandChecked, decided(call, allowed=allowed))
        else:
            results.calls[call.tool_call_id] = in_words(result)
            await reporter.add(ToolReturned, returned_later(call, result))
    return results
