"""The tool that runs a shell command in a workplace."""

from __future__ import annotations

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_worker.shared.containers import Ended
from benethos_officina_worker.shared.parts import SKILLS, Parts
from benethos_officina_worker.tools.surroundings import Commands, Context

# A longer command could not be shown as a whole to a person or to the judge.
MAX_COMMAND = 8_000
# The shell says this of a program that was ended because nobody read on.
_NOBODY_READS = 141


async def run_command(context: Context, command: str) -> str:
    """Run a command in a POSIX shell. It begins in the working directory.

    It runs in a sandbox that sees nothing but your workplace. Every call
    begins a new shell. What it leaves in the files stays. A command is checked
    before it runs and can be refused. A person can be asked first. One that a fixed
    rule allows, such as a plain run of the tests, reaches no network and no remote.
    When the tests need the network, write `env` in front. The command is then judged
    like any other. A command is ended when it takes too long. A pipe ends with the exit
    code of its last part that failed, but a chain with `;` ends with the code of its
    last part alone.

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
    skills = await _restore_skills(context, command)
    if not context.tool_call_approved:
        await _pass_check(context, commands, command, skills)
    ended = await commands.run(context.tool_call_id or "", command)
    return in_words(ended, commands.within)


async def _restore_skills(context: Context, command: str) -> tuple[str, ...]:
    """Take back what a command changed in a skill, before one that names a skill.

    Whoever checks the command takes the programs of a skill as they were loaded. Return
    the names of these skills. What else lies beside them can be of the agent.
    """
    skills, parts = context.deps.skills, context.deps.works_in
    if skills is not None and isinstance(parts, Parts) and SKILLS in command:
        return await skills.restore(parts)
    return ()


async def _pass_check(
    context: Context, commands: Commands, command: str, skills: tuple[str, ...]
) -> None:
    """Return when a command may run now. Otherwise raise what ends the call."""
    call_id = context.tool_call_id or ""
    verdict = await commands.check(call_id, command, skills)
    if verdict.decision == "unsure" and commands.asks_person:
        # The same call comes again in a later turn, once a person allowed it.
        await context.deps.tree.ask_verdict(call_id, command, verdict.reason)
    if verdict.decision != "allow":
        raise ToolFailed(f"The command was refused and did not run. {verdict.reason}")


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
    elif ended.code == _NOBODY_READS:
        what = (
            f"The command ended with exit code {ended.code}. A later part of a pipe,"
            " such as `head`, stopped reading, and that ended the part before it early."
            " That alone is no failure. What stands behind the pipe with `&&` did not"
            " run."
        )
    else:
        what = f"The command ended with exit code {ended.code}."
    if ended.was_full:
        what += (
            " The sandbox had no room for another program, so it is started anew with"
            " the next command. What ran in the background has ended."
        )
    output = ended.output.replace("\x00", "\ufffd").rstrip()
    return f"{what}\n{output}" if output else f"{what} It wrote nothing."
