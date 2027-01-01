"""The tools for the threads of a project. The coordinator has them.

The server answers each call at once and writes the answer. None of the tools
waits for a thread.
"""

from __future__ import annotations

from benethos_officina_common.messaging.console import MAX_THREAD_MESSAGE
from benethos_officina_worker.tools.surroundings import Context
from benethos_officina_worker.tools.texts import refuse_unfit


async def list_threads(context: Context) -> str:
    """List the threads of the project with their state."""
    return await _ask(context, "list_threads")


async def open_thread(context: Context, title: str, task: str) -> str:
    """Open a thread and give it its first task.

    A thread is a line of runs that build on each other. Its agents know nothing but
    the task and the record of their thread, so the task must say everything. You do
    not wait for the result.

    Args:
        title: What the thread is about, in a few words.
        task: What is to be done, and how one sees that it is done.
    """
    refuse_unfit("title", title)
    refuse_unfit("task", task)
    return await _ask(context, "open_thread", title=title.strip(), task=task)


async def add_task(context: Context, thread: str, task: str) -> str:
    """Enter a task at the end of the line of a thread.

    It begins when the runs before it have ended. You do not wait for the result. A
    closed thread is opened again for it. What was confirmed of it before stays so.

    Args:
        thread: The short name of the thread.
        task: What is to be done. The agent gets the record of the thread.
    """
    refuse_unfit("task", task)
    return await _ask(context, "add_task", thread=thread, task=task)


async def read_thread(context: Context, thread: str) -> str:
    """Read the state of a thread, the record of its runs and its last answer.

    Args:
        thread: The short name of the thread.
    """
    return await _ask(context, "read_thread", thread=thread)


async def message_thread(context: Context, thread: str, text: str) -> str:
    """Write to the agent that is at work in a thread.

    It reads the text with its next request. No answer comes back to you.

    Args:
        thread: The short name of the thread.
        text: What the agent has to know now.
    """
    refuse_unfit("text", text, MAX_THREAD_MESSAGE)
    return await _ask(context, "message_thread", thread=thread, text=text)


async def answer_thread(context: Context, thread: str, answer: str) -> str:
    """Answer the question with which a thread waits.

    When you do not know the answer, ask a person with ask_above.

    Args:
        thread: The short name of the thread.
        answer: The answer.
    """
    refuse_unfit("answer", answer)
    return await _ask(context, "answer_thread", thread=thread, answer=answer)


async def release_thread(context: Context, thread: str) -> str:
    """Let the line of a thread go on that a run holds which failed or was stopped.

    Args:
        thread: The short name of the thread.
    """
    return await _ask(context, "release_thread", thread=thread)


async def close_thread(context: Context, thread: str, take_result: bool) -> str:
    """Close a thread. A further task opens it again.

    Args:
        thread: The short name of the thread.
        take_result: Whether its result is confirmed. The server then brings it into
            the branch that new threads start from, when the project does that. In a
            project that names its Git server the result leaves this system: it is
            pushed there, so that it can be merged. Say false for a thread that is
            given up.
    """
    return await _ask(context, "close_thread", thread=thread, take_result=take_result)


async def _ask(context: Context, kind: str, **fields: str | bool) -> str:
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), kind, **fields
    )
