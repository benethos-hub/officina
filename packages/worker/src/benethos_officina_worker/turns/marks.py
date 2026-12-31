"""The mark that a compaction leaves in the stored history of an agent."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelRequest

from benethos_officina_worker.turns.known import Known


class MarkError(Exception):
    """A stored mark cannot be read."""


class Mark(BaseModel):
    """What the history of an agent begins with once it was compacted."""

    model_config = ConfigDict(frozen=True)

    # The one message that takes the place of the history, in the form of a step.
    begins_with: str
    # The part of that message that the agent wrote itself.
    summary: str
    # What code needs from the steps before.
    known: Known
    # What a person asked this summary to keep. Every later one has to keep it too.
    keep: str | None = None

    @property
    def message(self) -> ModelRequest:
        """The message that the history begins with."""
        (message,) = ModelMessagesTypeAdapter.validate_json(self.begins_with)
        if not isinstance(message, ModelRequest):
            raise MarkError("A mark holds an answer in the place of a request.")
        return message


def mark_with(
    message: ModelRequest, summary: str, known: Known, keep: str | None = None
) -> Mark:
    """Return the mark for a new beginning."""
    data = ModelMessagesTypeAdapter.dump_json([message])
    return Mark(begins_with=data.decode(), summary=summary, known=known, keep=keep)
