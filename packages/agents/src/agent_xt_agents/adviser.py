"""Ask a larger model one question."""

from __future__ import annotations

from typing import Any

from pydantic_ai import RunContext, Tool
from pydantic_ai.direct import model_request
from pydantic_ai.exceptions import AgentRunError, ToolFailed
from pydantic_ai.messages import ModelRequest
from pydantic_ai.models import Model

from agent_xt_agents.texts import refuse_unfit


def adviser_tool(model: Model) -> Tool[Any]:
    """Return the tool that asks this model."""

    async def ask_model(context: RunContext[Any], question: str) -> str:
        """Ask a larger model, when you have a question that you cannot answer.

        It sees nothing but the question and has no tools, so the question
        must say everything. Ask it before you ask the level above. What it
        answers can be wrong.

        Args:
            question: The question, with all that is needed to answer it.
        """
        refuse_unfit("question", question)
        limits = context.usage_limits
        try:
            if limits is not None:
                limits.check_before_request(context.usage)
            # The question counts as a request of the turn.
            context.usage.requests += 1
            answer = await model_request(
                model, [ModelRequest.user_text_prompt(question)]
            )
        except AgentRunError as error:
            raise ToolFailed(
                f"The larger model did not answer: {type(error).__name__}."
            ) from None
        if not answer.text:
            raise ToolFailed("The larger model gave an empty answer.")
        return answer.text

    return Tool(ask_model, takes_ctx=True)
