"""Shorten the history of an agent when it has become long.

The agent keeps in the memory what matters, and then it writes a summary. The history
begins anew with one message then, which is stored as a mark.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Iterable, Sequence
from typing import Final

from pydantic_ai.messages import ModelMessage, ModelRequest, ToolCallPart
from pydantic_ai.models import Model

from benethos_officina_common.messaging.event_data import (
    MAX_CALLS_NAMED,
    AgentCompactedData,
    CompactionCause,
    CompactionFailedData,
)
from benethos_officina_common.messaging.events import AgentCompacted, CompactionFailed
from benethos_officina_common.texts import MAX_NAMES, cut_text
from benethos_officina_worker.models import compact_at
from benethos_officina_worker.shared.errors import ServerConnectionError, TurnOverError
from benethos_officina_worker.tools.calls import given_id
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.turns.agent import RunnableAgent
from benethos_officina_worker.turns.beginning import AskBeginning
from benethos_officina_worker.turns.conversation import Conversation
from benethos_officina_worker.turns.failures import name_of, told_of
from benethos_officina_worker.turns.marks import mark_with
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.requests import RequestsOfCompaction
from benethos_officina_worker.turns.size import without_newest_results
from benethos_officina_worker.turns.trouble import pause_reason
from benethos_officina_worker.turns.wording import (
    MOST_OF_SUMMARY,
    SUMMARY_SIZE,
    ask_for_less,
    ask_for_points,
    ask_for_summary,
    beginning_after,
)

# How many of the requests of a compaction the memory gets at the most.
_FOR_POINTS: Final = 4

_log = logging.getLogger(__name__)


class SummaryError(Exception):
    """An agent wrote no summary that can take the place of its history."""


class Compacting:
    """Says when the history of an agent is compacted, and does it.

    Without ``begin`` that never happens. ``tools`` are those of its type. ``in_front``
    is the talk of a chat. The model gets it before the history, and it stays there.
    """

    def __init__(
        self,
        agent: RunnableAgent,
        tools: Collection[str],
        conversation: Conversation,
        around: Surroundings,
        reporter: Reporter,
        begin: AskBeginning | None,
        in_front: Sequence[ModelMessage] = (),
    ) -> None:
        self._agent = agent
        self._in_front = in_front
        self._tools = tools
        self._conversation = conversation
        self._around = around
        self._reporter = reporter
        self._begin = begin
        model = agent.model
        self.window = self._limit = None
        if isinstance(model, Model):
            self.window = model.context_window
            self._limit = None if begin is None else compact_at(model)

    @property
    def next_size(self) -> int | None:
        """The size of the context at which the history is compacted next."""
        if self._limit is None:
            return None
        return self._conversation.next_size(self._limit)

    async def when_due(self) -> bool:
        """Compact the history when it is time for it, before a request to the model.

        Return whether the history begins anew. When that failed, it is as it was.
        """
        conversation, limit = self._conversation, self.next_size
        # Without an answer nothing was done since the beginning or the mark.
        if self._begin is None or limit is None or not conversation.responses:
            return False
        wish = conversation.wish
        if wish is None and conversation.size < limit:
            return False
        cause: CompactionCause = "limit" if wish is None else "person"
        return await self._try(self._begin, cause, conversation.messages)

    async def after_refusal(self) -> bool:
        """Compact the history when the model refused a request as too large.

        It took the one before. So the summary is written without the newest results.
        Return whether the history begins anew.
        """
        messages, left_out = without_newest_results(self._conversation.messages)
        if self._begin is None or not left_out:
            return False
        return await self._try(self._begin, "too_large", messages, left_out)

    async def _try(
        self,
        begin: AskBeginning,
        cause: CompactionCause,
        messages: Sequence[ModelMessage],
        left_out: Sequence[ToolCallPart] = (),
    ) -> bool:
        conversation = self._conversation
        size, wish = conversation.size, conversation.wish
        try:
            await self._compact(begin, cause, size, messages, left_out)
        except (ServerConnectionError, TurnOverError):
            raise
        except Exception as error:
            _log.warning("A history stays as it is: %s", type(error).__name__)
            if conversation.wish == wish:
                conversation.wish = None
            await self._report_failure(error, cause, size)
            if cause == "too_large" and pause_reason(error) is not None:
                # The request cannot be made smaller now, but it can be later.
                raise
            return False
        return True

    async def _compact(
        self,
        begin: AskBeginning,
        cause: CompactionCause,
        size: int,
        messages: Sequence[ModelMessage],
        left_out: Sequence[ToolCallPart],
    ) -> None:
        conversation, wish = self._conversation, self._conversation.wish
        requests = RequestsOfCompaction(
            self._agent,
            conversation,
            self._around,
            self._reporter,
            [*self._in_front, *messages],
            meets=None if wish is None else wish.id,
            window=self.window,
            compacts_at=self.next_size,
        )
        notes = "write_note" in self._tools
        keeps = notes or "mark_point" in self._tools
        if keeps:
            await requests.ask(ask_for_points(notes=notes), "points", _FOR_POINTS)
        # It is asked for behind the points, since it names them.
        beginning = await begin(self._around.from_repository)
        # A new wish takes the place of the last one, also when it names nothing.
        new, keep = beginning.new, conversation.keep if wish is None else wish.keep
        summary = await _summary(
            requests, ask_for_summary(keep, new.left_out, first=not keeps)
        )
        known = conversation.known
        message = beginning_after(
            beginning.prompt, new, summary, known.skills, left_out
        )
        await conversation.begin_anew(mark_with(message, summary, known, keep))
        # The agent can open each of them again.
        self._around.pictures.count = 0
        used = [one.usage for one in requests.answers]
        compacted = AgentCompactedData(
            context_tokens=size,
            asked_by=cause,
            keep=keep,
            summary=cut_text(summary),
            messages=tuple(one.id for one in new.messages),
            answers=_named(one.call_id for one in new.answers),
            points=new.numbers,
            skills=known.skills[:MAX_NAMES],
            left_out=_named(one.tool_call_id for one in left_out),
            requests=len(used),
            input_tokens=sum(one.input_tokens for one in used),
            cache_read_tokens=sum(one.cache_read_tokens for one in used),
            output_tokens=sum(one.output_tokens for one in used),
        )
        await self._reporter.add(AgentCompacted, compacted)

    async def _report_failure(
        self, error: Exception, cause: CompactionCause, size: int
    ) -> None:
        limit = self._limit
        failed = CompactionFailedData(
            reason=cut_text(told_of(error) or name_of(error)),
            asked_by=cause,
            next_at=limit and self._conversation.next_size(limit, tried_at=size),
        )
        await self._reporter.add(CompactionFailed, failed)


async def _summary(requests: RequestsOfCompaction, asked: ModelRequest) -> str:
    """Return the summary of an agent, or raise ``SummaryError``."""
    summary = await requests.ask(asked, "summary") or ""
    if len(summary) > SUMMARY_SIZE and requests.left:
        shorter = await requests.ask(ask_for_less(len(summary)), "shorter_summary")
        summary = shorter or summary
    if not summary.strip():
        raise SummaryError("The model wrote no summary.")
    if len(summary) > MOST_OF_SUMMARY:
        raise SummaryError(
            f"The summary has {len(summary):,} characters. {MOST_OF_SUMMARY:,} are the"
            " most."
        )
    return summary


def _named(call_ids: Iterable[str]) -> tuple[str, ...]:
    """Return the newest calls, as many as an event names."""
    return tuple(given_id(one) for one in call_ids)[-MAX_CALLS_NAMED:]
