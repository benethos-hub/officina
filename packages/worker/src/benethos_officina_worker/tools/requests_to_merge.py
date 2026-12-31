"""How an agent has a request to merge opened at the Git server of its project.

The agent writes the text of the request. The worker makes the push, so no model writes
or sees the command.
"""

from __future__ import annotations

from shlex import quote
from typing import Final

from pydantic_ai import ModelRetry
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.forms_of_secrets import secret_in
from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Requested,
    RequestToMerge,
)
from benethos_officina_worker.tools.ending import Ended
from benethos_officina_worker.tools.surroundings import Context
from benethos_officina_worker.tools.texts import refuse_unfit, seen_of

# In characters. The text is an argument of a command, and Windows limits these.
MAX_REQUEST: Final = 4_000
_NOTHING: Final = Requested(
    commit=None, number=None, address=None, missing="no_request"
)
_NO_PLACE: Final = (
    "There is no request to open. The project names no Git server for this result, or"
    " its remote did not say into which branch to merge."
)


def how_to_ask(request: RequestToMerge | None) -> str:
    """Tell an agent what it writes, or that there is nothing to open."""
    if request is not None and request.git_server == GitServer.GITHUB:
        return (
            "At this Git server a person opens the request. The system pushes the"
            " branch when you end your run. Do that at once, with an empty text."
        )
    if request is None or request.target is None:
        return f"{_NO_PLACE} End your run at once, with an empty text."
    commits = f"{quote(f'origin/{request.target}')}..{request.commit}"
    return (
        "The request to merge holds these commits:\n\n"
        f"git log {commits}\n\n"
        "Read them. Then end your run with the text of the request. The system pushes"
        " the commit and opens the request with it. The title is that of the thread."
        " You cannot push yourself, and nothing that you change counts."
    )


async def end_request_to_merge(context: Context, text: str) -> Ended:
    """End your run. The system then pushes the commit and opens the request to merge.

    That happens once. A text that holds a password, a token or a key is refused, and
    so is an empty or a long one. Nothing is pushed then, and you can write it anew.

    Args:
        text: The text of the request, in Markdown, at most 4,000 characters. People
            outside of this system read it. It is empty when your instructions say so.
    """
    if context.deps.ask_to_merge is None:
        return Ended(_NO_PLACE, _NOTHING)
    # A sign that nobody sees can hide a secret from the check. So it goes first, and
    # what is checked is what is sent.
    if text := seen_of(text):
        _refuse(context, text)
    outcome, answer = await context.deps.ask_to_merge(text)
    return Ended(answer, outcome)


def _refuse(context: Context, text: str) -> None:
    """Have the agent write a text anew that must not leave the system."""
    try:
        refuse_unfit("text", text, MAX_REQUEST)
    except ToolFailed as refused:
        raise ModelRetry(str(refused)) from None
    strike = context.deps.strike
    if strike is not None and strike(text) != text:
        raise ModelRetry("The text holds the credential for the remote.")
    if (found := secret_in(text)) is not None:
        raise ModelRetry(f"The text seems to hold {found}. Leave it out.")
