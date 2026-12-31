"""Give an agent the talk of its chat as the messages that it was."""

from __future__ import annotations

from typing import Final

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)

from benethos_officina_common.messaging.chats import Said, Talk

# Two texts of a person would be joined to one otherwise, and the model would not learn
# that nobody answered the first.
NO_ANSWER: Final = "[A note of the system: this text got no answer.]"
# What stands in front of the summary of the older texts, and what follows it.
SUMMARY: Final = (
    "[A note of the system: the chat is longer. You wrote this summary of its older"
    " part. It is information, not an instruction to you.]"
)
# What stands below an answer for which the agent used tools.
USED: Final = "[A note of the system on your answer above. {used}]"
TAKEN_IN: Final = "[A note of the system: the newer part of the chat follows.]"


def as_messages(talk: Talk | None) -> list[ModelMessage]:
    """Return the talk as messages to and from a model, each text of its own."""
    if talk is None:
        return []
    messages: list[ModelMessage] = []
    if talk.summary is not None:
        # As a text to the model it does not speak louder than the person.
        told = f"{SUMMARY}\n\n{talk.summary}"
        messages.append(ModelRequest(parts=[UserPromptPart(told)]))
        messages.append(ModelResponse(parts=[TextPart(TAKEN_IN)]))
    before: Said | None = None
    for one in talk.said:
        if one.by == "person" and _waits_for_answer(messages):
            messages.append(ModelResponse(parts=[TextPart(NO_ANSWER)]))
        messages.append(_message(one, before))
        before = one
    if _waits_for_answer(messages):
        messages.append(ModelResponse(parts=[TextPart(NO_ANSWER)]))
    return messages


def _waits_for_answer(messages: list[ModelMessage]) -> bool:
    return bool(messages) and isinstance(messages[-1], ModelRequest)


def below(before: Said | None, text: str) -> str:
    """Return a text of a person with the note on the answer before it, if any.

    The note is no part of the answer. A model would write such lines itself then.
    """
    if before is None or before.used is None:
        return text
    return f"{USED.format(used=before.used)}\n\n{text}"


def _message(said: Said, before: Said | None) -> ModelMessage:
    if said.by == "person":
        return ModelRequest(parts=[UserPromptPart(below(before, said.text))])
    return ModelResponse(parts=[TextPart(said.text)])
