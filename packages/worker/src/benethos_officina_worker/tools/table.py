"""Which tools an agent gets.

A new tool is a function in a module of this folder and a line in ``_TOOLS``.
Its name also stands in the shared contract, in ``agent_types.Tool``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from pydantic_ai.messages import BinaryImage

from benethos_officina_common.descriptions.agent_types import Tool
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.tools.changes import (
    change_file,
    write_file,
    write_in_temp,
)
from benethos_officina_worker.tools.commands import run_command
from benethos_officina_worker.tools.files import list_folder, read_file
from benethos_officina_worker.tools.folders import add_folder, remove_folder
from benethos_officina_worker.tools.instructions import change_instructions
from benethos_officina_worker.tools.links import add_link, remove_link
from benethos_officina_worker.tools.memory import (
    ask_about_point,
    change_point,
    leave_points,
    list_points,
    mark_out_of_date,
    mark_point,
    read_child,
    read_point,
    search_memory,
    set_outcome,
    take_back_point,
    take_in_point,
)
from benethos_officina_worker.tools.notes import write_note
from benethos_officina_worker.tools.project_files import (
    change_project_file,
    fetch_project_file,
    list_project_files,
    read_project_file,
    save_attachment,
    save_result,
    save_text,
)
from benethos_officina_worker.tools.removing import remove_attachment, remove_result
from benethos_officina_worker.tools.runs import read_run
from benethos_officina_worker.tools.skills import load_skill, read_skill_file
from benethos_officina_worker.tools.threads import (
    add_task,
    answer_thread,
    close_thread,
    list_threads,
    message_thread,
    open_thread,
    read_thread,
    release_thread,
)
from benethos_officina_worker.tools.tree import answer_agent, ask_above, spawn_agent
from benethos_officina_worker.tools.web import read_page, search_web

# A picture stands behind the text on it.
ToolFunction = Callable[..., Awaitable[str | list[str | BinaryImage]]]

_TOOLS: dict[Tool, ToolFunction] = {
    "read_file": read_file,
    "list_folder": list_folder,
    "write_file": write_file,
    "change_file": change_file,
    "run_command": run_command,
    "search_web": search_web,
    "read_page": read_page,
    "list_threads": list_threads,
    "open_thread": open_thread,
    "add_task": add_task,
    "read_thread": read_thread,
    "message_thread": message_thread,
    "answer_thread": answer_thread,
    "release_thread": release_thread,
    "close_thread": close_thread,
    "write_note": write_note,
    "read_run": read_run,
    "add_link": add_link,
    "remove_link": remove_link,
    "add_folder": add_folder,
    "remove_folder": remove_folder,
    "change_instructions": change_instructions,
    "save_attachment": save_attachment,
    "remove_attachment": remove_attachment,
    "remove_result": remove_result,
    "list_project_files": list_project_files,
    "read_project_file": read_project_file,
    "save_text": save_text,
    "change_project_file": change_project_file,
    "save_result": save_result,
    "fetch_project_file": fetch_project_file,
    "write_in_temp": write_in_temp,
    "mark_point": mark_point,
    "change_point": change_point,
    "take_back_point": take_back_point,
    "search_memory": search_memory,
    "list_points": list_points,
    "read_point": read_point,
    "read_child": read_child,
    "take_in_point": take_in_point,
    "leave_points": leave_points,
    "set_outcome": set_outcome,
    "mark_out_of_date": mark_out_of_date,
    "ask_about_point": ask_about_point,
}


def tools_for(briefing: Briefing) -> list[ToolFunction]:
    """Return the tools that the type names, those for skills and for the tree."""
    tools = [_TOOLS[name] for name in briefing.type.tools]
    if briefing.skills:
        tools += [load_skill, read_skill_file]
    folds = briefing.console is not None and briefing.console.folds
    # The server entered these runs by itself. Nobody is there to answer.
    # In a chat a question stands in the answer, and the person writes the next text.
    if not folds and briefing.ends is None and briefing.talk is None:
        tools.append(ask_above)
    if briefing.spawns:
        tools += [spawn_agent, answer_agent]
    return tools
