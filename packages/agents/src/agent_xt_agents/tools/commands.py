"""The tool that runs a shell command in a working copy."""

from __future__ import annotations

from pydantic_ai.exceptions import ToolFailed

from agent_xt_agents.shared.containers import Ended
from agent_xt_agents.tools.surroundings import Context

# A longer command could not be shown as a whole to a person or to the judge.
MAX_COMMAND = 8_000


async def run_command(context: Context, command: str) -> str:
    """Run a command in a POSIX shell. It begins in the working directory.

    It runs in a container that sees nothing but the working directory. Every call
    begins a new shell. What it leaves in the files stays. A command is checked
    before it runs and can be refused. It is ended when it takes too long.

    Args:
        command: The command as you would type it in the shell.
    """
    commands = context.deps.commands
    if commands is None:
        raise ToolFailed(
            "This worker cannot run commands. Do without them, or say that the task"
            " needs them."
        )
    if not command.strip():
        raise ToolFailed("The command is empty.")
    if len(command) > MAX_COMMAND:
        raise ToolFailed(
            f"The command has more than {MAX_COMMAND} characters. Write a file and"
            " run that."
        )
    if "\x00" in command or not command.isascii() and not _can_be_sent(command):
        raise ToolFailed("The command holds a character that is not valid.")
    verdict = await commands.check(context.tool_call_id or "", command)
    if verdict.decision != "allow":
        # Nobody is asked yet when the judge is unsure.
        raise ToolFailed(f"The command was refused and did not run. {verdict.reason}")
    return in_words(await commands.run(command), commands.within)


def _can_be_sent(command: str) -> bool:
    try:
        command.encode()
    except UnicodeEncodeError:
        return False
    return True


def in_words(ended: Ended, within: float) -> str:
    """Say to the model what came out of a command."""
    if ended.too_much:
        what = "The command wrote too much, so its output was not read to the end."
    elif ended.too_long:
        what = f"The command was ended after {within:g} seconds."
    else:
        what = f"The command ended with exit code {ended.code}."
    output = ended.output.replace("\x00", "\ufffd").rstrip()
    return f"{what}\n{output}" if output else f"{what} It wrote nothing."
