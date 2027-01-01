"""What a database holds of the catalog today can be read by the server of tomorrow.

There is an example for each kind of entry, with every field, as the database holds it.
Each other value that a field can choose from stands below it. A test fails when one of
these goes away, and another one when something is new and stands in no example.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_server.data.storage.catalog_entries import entry_of

CANNOT_BE_READ = (
    "A database of today can hold this entry, and the server cannot read it any more."
    " Give a new field a default. After any other change raise the revision in"
    " migrations/versions/first_tables.py, and take out of the examples what is gone."
)
IN_NO_EXAMPLE = (
    "This is new and stands in no example, so nobody would notice when it goes away"
    " again. Add it to the examples. That alone needs no new revision of the tables."
)

EXAMPLES: dict[str, dict[str, Any]] = {
    "agent_type": {
        "name": "writer",
        "description": "Writes a text.",
        "model": "example/model",
        "effort": "low",
        "tools": [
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
        ],
        "spawns": ["reader"],
        "workflows": ["new-text"],
        "workplace": "own",
        "keeps_work": True,
        "network": False,
        "remote": False,
        "checks": "careful",
        "memory": "all",
        "talks_to_person": False,
        "skills": ["pdf"],
        "instructions": "Write the text.",
    },
    "workflow": {
        "name": "new-text",
        "description": "For a text that is not there yet.",
        "lead": "writer",
        "reviewer": "reader",
        "instructions": "Write it, and have it read.",
    },
    "check": {
        "name": "careful",
        "description": "Lets a command pass that changes nothing.",
        "allow": ["git status"],
        "refuse": ["git push .*"],
        "judge": "example/model",
        "person": True,
        "instructions": "Look at the command.",
    },
}
OTHER_VALUES: dict[str, dict[str, list[Any]]] = {
    "agent_type": {
        "effort": [None, "medium", "high", "xhigh", "max"],
        "workflows": [None],
        "workplace": ["none", "parent"],
        "checks": [None],
        "memory": ["parent", "own", "none"],
        "skills": ["all"],
    },
    "workflow": {"reviewer": [None]},
    "check": {},
}


def _entries(kind: str) -> Iterator[dict[str, Any]]:
    """The example of a kind, and one more for each other value."""
    yield EXAMPLES[kind]
    for field, values in OTHER_VALUES[kind].items():
        for value in values:
            yield EXAMPLES[kind] | {field: value}


def _wrong(error: ValidationError) -> Iterator[str]:
    """What the server stumbles over, after the name of its field."""
    for one in error.errors():
        value = "missing" if one["type"] == "missing" else one["input"]
        yield f"{one['loc'][0]}: {value}"


@pytest.mark.parametrize("kind", EXAMPLES)
def test_what_a_database_holds_can_be_read(kind: Any) -> None:
    for content in _entries(kind):
        try:
            entry_of(kind, json.dumps(content))
        except ValidationError as error:
            pytest.fail(f"{CANNOT_BE_READ} {[*_wrong(error)]}", pytrace=False)


def _choices(form: Any) -> Iterator[Any]:
    """Every value that a part of a JSON schema names."""
    if isinstance(form, dict):
        yield from form.get("enum", [])
        if "const" in form:
            yield form["const"]
        if form.get("type") == "null":
            yield None
        for part in form.values():
            yield from _choices(part)
    elif isinstance(form, list):
        for part in form:
            yield from _choices(part)


@pytest.mark.parametrize(
    ("kind", "form"),
    [("agent_type", AgentType), ("workflow", Workflow), ("check", Check)],
    ids=EXAMPLES,
)
def test_the_examples_hold_every_field_and_value(
    kind: str, form: type[BaseModel]
) -> None:
    held = set(EXAMPLES[kind])
    for content in _entries(kind):
        for field, value in content.items():
            values = value if isinstance(value, list) else [value]
            held |= {f"{field}: {one}" for one in values}
    fields = form.model_json_schema()["properties"]
    known = set(fields)
    for field, part in fields.items():
        known |= {f"{field}: {one}" for one in _choices(part)}
    new = sorted(known - held)
    if new:
        pytest.fail(f"{IN_NO_EXAMPLE} {new}", pytrace=False)
