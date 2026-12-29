"""Search the web for one agent in one turn."""

from __future__ import annotations

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.models import Model

from agent_xt_agents.turns.reporting import Reporter, searched
from agent_xt_agents.web.search import Searched, SearchError, search
from agent_xt_common.messaging.events import WebSearched

# The most searches in one turn. A search costs about as much as a small run.
MAX_SEARCHES = 3


class WebOfAgent:
    """Searches with the model that the settings of the worker name."""

    def __init__(self, searcher: Model, reporter: Reporter) -> None:
        self._searcher = searcher
        self._reporter = reporter
        self._searches = 0

    async def search(self, call_id: str, question: str) -> Searched:
        if self._searches == MAX_SEARCHES:
            raise ToolFailed(
                f"You have searched {MAX_SEARCHES} times. More is not possible now."
                " Work with what you have, and say what stays open."
            )
        # Counted first, since several calls of one answer run at the same time.
        self._searches += 1
        failure = "It returned no page."
        try:
            result = await search(self._searcher, question)
        except SearchError as error:
            result, failure = Searched(), str(error)
        # Reported when it failed too. The question has left the system.
        await self._reporter.add(WebSearched, searched(call_id, question, result))
        if not result.found:
            raise ToolFailed(f"The search gave nothing. {failure}")
        return result
