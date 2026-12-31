"""How an agent opens a request to merge at the Git server of its project.

A push opens it. Each product takes another one, and a push for the wrong product can
succeed and open nothing. So the worker writes the command, and at the end it asks the
remote itself.
"""

from __future__ import annotations

from shlex import quote
from typing import Final

from pydantic_ai import ModelRetry

from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Requested,
    RequestToMerge,
)
from benethos_officina_worker.tools.ending import Ended
from benethos_officina_worker.tools.surroundings import Context

# The file with the text of the request, in the part for work in between.
_TEXT: Final = "request.md"
# A value of an option holds no new line. Each product has a form for it.
_IN_BASE64: Final = f'"{{base64}}$(base64 -w0 ../temp/{_TEXT})"'
_WITH_SIGNS: Final = f'"$(awk \'{{printf "%s\\\\n", $0}}\' ../temp/{_TEXT})"'
# A rule for commands does not know what stands in quotes. It would take a word behind
# one of these signs for a command.
_NOT_IN_A_TITLE = str.maketrans(
    {"(": "[", ")": "]", ";": ",", "|": "/", "&": "+", "`": "'"}
)
_NOTHING: Final = Requested(
    commit=None, number=None, address=None, missing="no_request"
)
_MISSING: Final = {
    "no_request": "The remote has no request to merge at the confirmed commit.",
    "not_pushed": "The remote does not have the branch at the confirmed commit.",
}


def command_for(request: RequestToMerge) -> str | None:
    """Return the push that opens a request, or ``None`` when it has no target."""
    title = quote(" ".join(request.title.split()).translate(_NOT_IN_A_TITLE))
    match request.git_server:
        case GitServer.FORGEJO | GitServer.GITEA:
            if request.target is None:
                return None
            place = f"refs/for/{request.target}/{request.branch}"
            options = [f"title={title}", f"description={_IN_BASE64}"]
        case GitServer.GITLAB:
            place = f"refs/heads/{request.branch}"
            # Without a target it is the branch that the remote names itself.
            into = request.target
            options = [
                "merge_request.create",
                *([] if into is None else [f"merge_request.target={quote(into)}"]),
                f"merge_request.title={title}",
                f"merge_request.description={_WITH_SIGNS}",
            ]
        case GitServer.GITHUB:
            place, options = f"refs/heads/{request.branch}", []
    push = f"git push origin {quote(f'{request.commit}:{place}')}"
    return " ".join([push, *(f"-o {one}" for one in options)])


def how_to_ask(request: RequestToMerge | None) -> str:
    """Tell an agent how it pushes, or that there is nothing to push to."""
    command = None if request is None else command_for(request)
    if request is None or command is None:
        return (
            "There is no place to push to. The project names no Git server any more, or"
            " its remote did not say into which branch to merge. So push nothing. End"
            " your run at once."
        )
    lines = []
    if request.git_server == GitServer.GITHUB:
        lines.append(
            "A push opens no request to merge at this Git server. Push the branch. A"
            " person opens the request there. Write no text for it."
        )
    else:
        if request.target is not None:
            lines.append(
                "The request holds these commits:\n\n"
                f"git log origin/{request.target}..{request.commit}"
            )
        lines.append(
            f"Write the text of the request into {_TEXT} in the part temp first. The"
            " command takes it from there. The title is in the command already."
        )
    lines += [
        "Push once, with exactly this command:",
        command,
        "When the remote refuses it since it has the same commit already, that is no"
        " failure. End your run then as after a push. After any other refusal try no"
        " other command. End your run and say what the remote answered.",
    ]
    return "\n\n".join(lines)


async def end_request_to_merge(context: Context, answer: str, pushed: bool) -> Ended:
    """End your run after the push. The system then asks the remote what it has.

    Args:
        answer: What you pushed and what the remote answered, in a few sentences. When
            it refused the push, say why.
        pushed: Whether the push went through, or the remote had the same commit
            already.
    """
    find = context.deps.find_request
    if find is None:
        return Ended(answer, _NOTHING)
    found = await find()
    if found.missing in _MISSING and pushed and not context.last_attempt:
        raise ModelRetry(
            f"{_MISSING[found.missing]} Look at what the push answered. When it did not"
            " go through, end your run with pushed set to false and say why."
        )
    return Ended(answer, found)
