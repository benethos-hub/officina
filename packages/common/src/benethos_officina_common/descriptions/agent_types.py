"""What makes an agent of a type: its model, its tools and its instructions."""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import Field

from benethos_officina_common.descriptions.skills import AllowedSkills
from benethos_officina_common.messages import Message
from benethos_officina_common.texts import BoundedText, GivenId

# The tools that a type can name. An agent gets the tools to spawn and to
# answer when its type may spawn others. Every agent can ask above.
Tool = Literal[
    "read_file",
    "list_folder",
    "write_file",
    "change_file",
    "run_command",
    "search_web",
    "read_page",
    "list_threads",
    "open_thread",
    "add_task",
    "read_thread",
    "message_thread",
    "answer_thread",
    "release_thread",
    "close_thread",
    "write_note",
    "read_run",
    "add_link",
    "remove_link",
    "add_folder",
    "remove_folder",
    "change_instructions",
    "save_attachment",
    "remove_attachment",
    "remove_result",
    "list_project_files",
    "read_project_file",
    "save_text",
    "change_project_file",
    "save_result",
    "fetch_project_file",
    "write_in_temp",
    "mark_point",
    "change_point",
    "take_back_point",
    "search_memory",
    "list_points",
    "read_point",
    "read_child",
    "take_in_point",
    "leave_points",
    "set_outcome",
    "mark_out_of_date",
    "ask_about_point",
]
# Those that need a workplace: they change something there, take a file out of it or
# bring one in.
CHANGING_TOOLS: Final[frozenset[Tool]] = frozenset(
    {
        "write_file",
        "change_file",
        "run_command",
        "save_result",
        "fetch_project_file",
        "write_in_temp",
    }
)
# Those that save a file of the project, and all that work with these files. Only a run
# of a project has them.
SAVING_TOOLS: Final[frozenset[Tool]] = frozenset(
    {"save_text", "change_project_file", "save_result", "save_attachment"}
)
PROJECT_FILE_TOOLS: Final[frozenset[Tool]] = SAVING_TOOLS | {
    "list_project_files",
    "read_project_file",
    "fetch_project_file",
}
# Those that work on files. An agent without a workplace has none of them in a project
# without a repository.
FILE_TOOLS: Final[frozenset[Tool]] = CHANGING_TOOLS | {"read_file", "list_folder"}
# Those for the threads of a project, for the earlier runs of its coordinator and for
# what it changes in the project. The server refuses them to every agent that does not
# work in the console.
CONSOLE_TOOLS: Final[frozenset[Tool]] = frozenset(
    {
        "list_threads",
        "open_thread",
        "add_task",
        "read_thread",
        "message_thread",
        "answer_thread",
        "release_thread",
        "close_thread",
        "read_run",
        "add_link",
        "remove_link",
        "add_folder",
        "remove_folder",
        "change_instructions",
        "save_attachment",
        "remove_attachment",
        "remove_result",
    }
)
# Those that reach outside of the system. An agent with one of them reads nothing above
# its own memory, unless its file says so.
OUTSIDE_TOOLS: Final[frozenset[Tool]] = frozenset({"search_web", "read_page"})
# Those for the memory. An agent that keeps none has none of them.
MEMORY_TOOLS: Final[frozenset[Tool]] = frozenset(
    {
        "mark_point",
        "write_note",
        "change_point",
        "take_back_point",
        "search_memory",
        "list_points",
        "read_point",
        "read_child",
        "take_in_point",
        "leave_points",
        "set_outcome",
        "mark_out_of_date",
        "ask_about_point",
    }
)
# What a coordinator has while it folds the summaries of its runs. It marks points and
# keeps its notes, but it decides on no point of others and asks nobody.
FOLDING_TOOLS: Final[frozenset[Tool]] = frozenset(
    {
        "write_note",
        "read_run",
        "mark_point",
        "change_point",
        "take_back_point",
        "search_memory",
        "list_points",
        "read_point",
    }
)
# Where an agent works: on the source, which it only reads, in a workplace of its own
# or in the one of its parent.
Place = Literal["none", "own", "parent"]

# How far an agent reads in the memory: every level above it, the one of its parent, or
# nothing but its own. With "none" it keeps no memory at all.
MemoryReach = Literal["all", "parent", "own", "none"]

# How much work a model puts into an answer, its thinking included.
Effort = Literal["low", "medium", "high", "xhigh", "max"]


# The server stores it for the agents that begin with it, and reads it with this
# class. It cannot read one that names a field or a tool that is gone from here, or
# one that lacks a field without a default. Such a change raises the revision of the
# tables.
class AgentType(Message):
    name: GivenId
    # One sentence for the agent that chooses a type.
    description: Annotated[BoundedText, Field(min_length=1)]
    # The logical name of its model.
    model: GivenId
    # Without it the model works as its provider has set it.
    effort: Effort | None = None
    tools: tuple[Tool, ...]
    # The names of the types that it may spawn.
    spawns: tuple[GivenId, ...]
    # The workflows that are described to its agents, of those that they can have led.
    # Without it these are all of them.
    workflows: tuple[GivenId, ...] | None = None
    workplace: Place = "none"
    # Whether what it changes in a copy of its own comes back as a branch.
    keeps_work: bool = True
    # Whether its commands have a network.
    network: bool = False
    # Whether it works with the remote of the project.
    remote: bool = False
    # The name of the check for its commands.
    checks: GivenId | None = None
    # The server sets it for a file that says nothing.
    memory: MemoryReach
    # Whether a person reads what its agents answer. They get the language for that.
    talks_to_person: bool = False
    # The skills that its agents may use, as far as the project allows them too.
    skills: AllowedSkills = ()
    instructions: Annotated[BoundedText, Field(min_length=1)]
