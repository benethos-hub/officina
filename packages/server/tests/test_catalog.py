"""The agent types come from files, and a wrong file is named."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import (
    CONSOLE_TOOLS,
    AgentType,
)
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.descriptions.workflows import Workflow
from benethos_officina_server.domain.catalog import DescriptionError, read_catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.runs.first_agents import (
    coordinator_of,
    first_type,
)

SHIPPED = Path(__file__).resolve().parents[3] / "config"
READER = """\
---
name: reader
description: Reads files.
model: default
tools: [read_file, list_folder]
---

Read what the task needs.

---
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    types = tmp_path / "agent-types"
    types.mkdir()
    (types / "reader.md").write_text(READER, encoding="utf-8")
    (tmp_path / "workflows").mkdir()
    for name in ("dispatcher", "coordinator", "chat-partner"):
        _write(tmp_path, f"{name}.md", f"name: {name}", "description: x", "model: x")
    return tmp_path


def _write(
    folder: Path,
    name: str,
    *fields: str,
    body: str = "Do it.",
    kind: str = "agent-types",
) -> None:
    text = "\n".join(["---", *fields, "---", body])
    (folder / kind / name).write_text(text, encoding="utf-8")


def test_a_type_is_read_with_its_fields_and_its_body(folder: Path) -> None:
    _write(
        folder,
        "lead.md",
        "name: lead",
        "description: Leads.",
        "model: large",
        "spawns: [reader, lead]",
    )
    catalog = read_catalog(folder)
    assert catalog.type("reader") == AgentType(
        name="reader",
        description="Reads files.",
        model="default",
        tools=("read_file", "list_folder"),
        spawns=(),
        memory="all",
        # A line in the body does not end it.
        instructions="Read what the task needs.\n\n---",
    )
    lead = catalog.type("lead")
    assert lead is not None
    assert (lead.tools, lead.spawns) == ((), ("reader", "lead"))
    assert catalog.root.name == "dispatcher"
    assert catalog.type("writer") is None


@pytest.mark.parametrize(
    ("fields", "memory"),
    [
        (["tools: [read_file]"], "all"),
        # What such an agent read could leave the system.
        (["tools: [read_file, search_web]"], "own"),
        (["tools: [read_page]"], "own"),
        (["tools: [read_page]", "memory: parent"], "parent"),
        (["network: true"], "own"),
        (["network: true", "memory: all"], "all"),
        (["memory: none"], "none"),
    ],
)
def test_a_type_says_how_far_its_agents_read(
    fields: list[str], memory: str, folder: Path
) -> None:
    _write(folder, "other.md", *HEAD, *fields)
    kind = read_catalog(folder).type("other")
    assert kind is not None
    assert kind.memory == memory


HEAD = ["name: other", "description: Another one.", "model: default"]


@pytest.mark.parametrize(
    ("fields", "body", "sentence"),
    [
        (HEAD[:2], "x", "The field model of the file agent-types/other.md is wrong"),
        ([*HEAD, "tools: [shell]"], "x", "The field tools of"),
        ([*HEAD, "spawns: [writer]"], "x", "names the unknown type writer"),
        ([*HEAD, "colour: red"], "x", "The field colour of"),
        (["name: ''", *HEAD[1:]], "x", "The field name of"),
        (["name: reader", *HEAD[1:]], "x", "have the same name reader"),
        (HEAD, " ", "has a body that cannot be used"),
        (["name: [", *HEAD[1:]], "x", "is no YAML"),
        (["only words"], "x", "holds no fields"),
        (["1: x"], "x", "holds no fields"),
        ([*HEAD, "tools: [read_file]", "tools: []"], "x", "the field tools stands"),
        (["? [a, b]\n: c"], "x", "no plain name"),
        (["!!python/object/apply:os.getcwd []"], "x", "is no YAML"),
    ],
)
def test_a_file_that_is_wrong_is_named(
    fields: list[str], body: str, sentence: str, folder: Path
) -> None:
    _write(folder, "other.md", *fields, body=body)
    with pytest.raises(DescriptionError) as failure:
        read_catalog(folder)
    assert sentence in str(failure.value)
    assert "other.md" in str(failure.value)
    assert len(str(failure.value).splitlines()) == 1


def test_a_file_without_a_head_is_named(folder: Path) -> None:
    (folder / "agent-types" / "other.md").write_text("Do it.", encoding="utf-8")
    with pytest.raises(DescriptionError, match="other.md does not begin"):
        read_catalog(folder)


@pytest.mark.parametrize(
    "begin", ["\ufeff---", "--- "], ids=["mark of the encoding", "space"]
)
def test_a_file_of_another_editor_is_read(begin: str, folder: Path) -> None:
    text = "\n".join([begin, *HEAD, "network: true", "--- ", "Do it."])
    (folder / "agent-types" / "other.md").write_text(text, encoding="utf-8")
    kind = read_catalog(folder).type("other")
    assert kind is not None
    assert (kind.instructions, kind.network) == ("Do it.", True)


def test_a_folder_without_the_first_type_is_refused(tmp_path: Path) -> None:
    with pytest.raises(DescriptionError, match="There is no folder"):
        read_catalog(tmp_path)
    (tmp_path / "agent-types").mkdir()
    (tmp_path / "workflows").mkdir()
    with pytest.raises(DescriptionError, match="no agent type dispatcher"):
        read_catalog(tmp_path)
    _write(tmp_path, "one.md", "name: dispatcher", "description: x", "model: x")
    with pytest.raises(DescriptionError, match="no agent type coordinator"):
        read_catalog(tmp_path)
    _write(tmp_path, "two.md", "name: coordinator", "description: x", "model: x")
    with pytest.raises(DescriptionError, match="no agent type chat-partner"):
        read_catalog(tmp_path)


WORKFLOW = ["name: read", "description: Reads.", "lead: reader"]


def test_a_workflow_is_read_with_its_fields_and_its_body(folder: Path) -> None:
    _write(folder, "read.md", *WORKFLOW, kind="workflows")
    catalog = read_catalog(folder)
    read = Workflow(
        name="read", description="Reads.", lead="reader", instructions="Do it."
    )
    assert catalog.workflow("read") == read
    assert catalog.workflow("write") is None
    # Those who may spawn its lead see it.
    (choice,) = catalog.workflows_led_by(["other", "reader"])
    assert (choice.name, choice.description, choice.lead) == (
        "read",
        "Reads.",
        "reader",
    )
    assert catalog.workflows_led_by(["other"]) == ()


LED = "spawns: [reader]"


@pytest.mark.parametrize(
    ("fields", "told"),
    [
        ([LED], ["read", "search"]),
        ([LED, "workflows: []"], []),
        ([LED, "workflows: [search]"], ["search"]),
        # Its agents get them in the order in which it names them.
        ([LED, "workflows: [search, read]"], ["search", "read"]),
        ([], []),
    ],
)
def test_a_type_says_which_workflows_its_agents_are_told_of(
    fields: list[str], told: list[str], folder: Path
) -> None:
    _write(folder, "read.md", *WORKFLOW, kind="workflows")
    _write(folder, "search.md", "name: search", *WORKFLOW[1:], kind="workflows")
    _write(folder, "other.md", *HEAD, *fields)
    catalog = read_catalog(folder)
    kind = catalog.type("other")
    assert kind is not None
    assert [one.name for one in catalog.workflows_for(kind)] == told
    # A type that was stored before can name one that is gone by now.
    before = kind.model_copy(update={"workflows": ("gone", "read")})
    left = [one.name for one in catalog.workflows_for(before)]
    assert left == (["read"] if kind.spawns else [])


@pytest.mark.parametrize(
    "fields",
    [
        [LED, "workflows: [write]"],
        # It does not spawn the lead.
        ["workflows: [read]"],
        # The server alone begins this one.
        [LED, "workflows: [bring-together]"],
    ],
)
def test_a_type_names_only_a_workflow_that_it_can_have_led(
    fields: list[str], folder: Path
) -> None:
    _write(folder, "read.md", *WORKFLOW, kind="workflows")
    of_server = "name: bring-together"
    _write(folder, "join.md", of_server, *WORKFLOW[1:], kind="workflows")
    _write(folder, "other.md", *HEAD, *fields)
    with pytest.raises(DescriptionError, match="other.md names the workflow .* cannot"):
        read_catalog(folder)


@pytest.mark.parametrize(
    ("fields", "sentence"),
    [
        (WORKFLOW[:2], "The field lead of the file workflows/other.md is wrong"),
        (
            ["name: other", "description: x", "lead: writer"],
            "names the unknown type writer",
        ),
        (WORKFLOW, "have the same name read"),
        (
            ["name: other", "description: x", "lead: reader", "reviewer: writer"],
            "names the unknown type writer",
        ),
    ],
)
def test_a_workflow_that_is_wrong_is_named(
    fields: list[str], sentence: str, folder: Path
) -> None:
    _write(folder, "a.md", *WORKFLOW, kind="workflows")
    _write(folder, "other.md", *fields, kind="workflows")
    with pytest.raises(DescriptionError) as failure:
        read_catalog(folder)
    assert sentence in str(failure.value)
    assert "workflows/other.md" in str(failure.value)


CHECK = ["name: careful", "description: Asks.", "judge: small", "person: true"]
OTHER_CHECK = ["name: other", *CHECK[1:]]
ENGINEER = [
    "name: engineer",
    "description: Changes files.",
    "model: default",
    "tools: [run_command]",
    "workplace: own",
    "checks: careful",
]


def test_a_type_that_runs_commands_is_read_with_its_check(folder: Path) -> None:
    (folder / "checks").mkdir()
    rules = ["allow: ['git status( .*)?']", "refuse: ['sudo .*']"]
    _write(folder, "careful.md", *CHECK, *rules, kind="checks")
    _write(
        folder,
        "engineer.md",
        *ENGINEER,
        "network: true",
        "remote: true",
        "effort: high",
        "talks_to_person: true",
        "keeps_work: false",
    )
    catalog = read_catalog(folder)
    engineer = catalog.type("engineer")
    assert engineer is not None
    assert (engineer.workplace, engineer.network) == ("own", True)
    assert (engineer.remote, catalog.root.remote) == (True, False)
    assert (engineer.effort, catalog.root.effort) == ("high", None)
    assert (engineer.talks_to_person, catalog.root.talks_to_person) == (True, False)
    assert (engineer.keeps_work, catalog.root.keeps_work) == (False, True)
    assert catalog.check_of(engineer) == Check(
        name="careful",
        description="Asks.",
        allow=("git status( .*)?",),
        refuse=("sudo .*",),
        judge="small",
        person=True,
        instructions="Do it.",
    )
    assert catalog.check_of(catalog.root) is None


@pytest.mark.parametrize(
    ("fields", "sentence"),
    [
        ([*HEAD, "tools: [write_file]"], "the tool write_file and no workplace"),
        ([*HEAD, "tools: [change_file]"], "the tool change_file and no workplace"),
        ([*ENGINEER[:4], "checks: careful"], "the tool run_command and no workplace"),
        (ENGINEER[:5], "the tool run_command and no check"),
        ([*HEAD, "checks: careful"], "names the unknown check careful"),
        ([*HEAD, "workplace: shared"], "The field workplace of"),
        ([*HEAD, "working_copy: own"], "Its name is workplace now."),
        ([*HEAD, "effort: off"], "The field effort of"),
        ([*HEAD, "remote: true"], "the remote and no tool run_command"),
        ([*ENGINEER, "remote: true"], "the remote and no network"),
    ],
)
def test_a_tool_without_what_guards_it_is_refused(
    fields: list[str], sentence: str, folder: Path
) -> None:
    _write(folder, "other.md", *fields)
    with pytest.raises(DescriptionError) as failure:
        read_catalog(folder)
    assert sentence in str(failure.value)
    assert "agent-types/other.md" in str(failure.value)


@pytest.mark.parametrize(
    ("fields", "sentence"),
    [
        (CHECK[:3], "The field person of the file checks/other.md is wrong"),
        ([*CHECK, "allow: ['git (status']"], "a pattern is no regular expression"),
        (CHECK, "have the same name careful"),
        ([*OTHER_CHECK, "extends: none"], "extends the unknown check none."),
        ([*OTHER_CHECK, "extends: other"], "the check other, which extends one itself"),
    ],
)
def test_a_check_that_is_wrong_is_named(
    fields: list[str], sentence: str, folder: Path
) -> None:
    (folder / "checks").mkdir()
    _write(folder, "a.md", *CHECK, kind="checks")
    _write(folder, "other.md", *fields, kind="checks")
    with pytest.raises(DescriptionError) as failure:
        read_catalog(folder)
    assert sentence in str(failure.value)
    assert "checks/other.md" in str(failure.value)


def test_a_check_that_extends_another_one_is_whole(folder: Path) -> None:
    (folder / "checks").mkdir()
    rules = ["allow: ['git status']", "refuse: ['sudo .*']"]
    _write(folder, "a.md", *CHECK, *rules, kind="checks", body="Look first.")
    more = [
        "extends: careful",
        "allow: [date]",
        "refuse: ['git push']",
        "person: false",
    ]
    _write(folder, "other.md", *OTHER_CHECK[:-1], *more, kind="checks")
    _write(folder, "engineer.md", *ENGINEER[:-1], "checks: other")
    catalog = read_catalog(folder)
    engineer = catalog.type("engineer")
    assert engineer is not None
    # Who judges and whether a person is asked it says by itself.
    assert catalog.check_of(engineer) == Check(
        name="other",
        description="Asks.",
        allow=("git status", "date"),
        refuse=("sudo .*", "git push"),
        judge="small",
        person=False,
        instructions="Look first.\n\nDo it.",
    )
    # The other one stays as it is.
    assert [(one.name, one.person, one.allow) for one in catalog.checks] == [
        ("careful", True, ("git status",)),
        ("other", False, ("git status", "date")),
    ]


def test_checks_that_are_too_long_together_are_refused(folder: Path) -> None:
    (folder / "checks").mkdir()
    extends = [*OTHER_CHECK, "extends: careful"]
    _write(folder, "a.md", *CHECK, kind="checks", body="a" * 8_000)
    # Two ends of a line stand between the texts.
    _write(folder, "other.md", *extends, kind="checks", body="a" * 7_998)
    read_catalog(folder)
    _write(folder, "other.md", *extends, kind="checks", body="a" * 7_999)
    with pytest.raises(DescriptionError) as failure:
        read_catalog(folder)
    assert str(failure.value) == (
        "The file checks/other.md is too long together with the check careful."
    )


def test_the_files_of_the_repository_can_be_read() -> None:
    """The first agent sees the workflow, and its lead every type it names."""
    catalog = read_catalog(SHIPPED)
    workflows = catalog.workflows_led_by(catalog.root.spawns)
    leads = [catalog.type(one.lead) for one in workflows]
    assert {(lead.name, lead.spawns) for lead in leads if lead} == {
        ("researcher", ("reader", "reviewer", "web-researcher")),
        (
            "engineer",
            (
                "change-reviewer",
                "builder",
                "package-integrator",
                "researcher",
                "adviser",
            ),
        ),
        ("architect", ("engineer", "researcher", "web-researcher", "adviser")),
        ("repository-reviewer", ("part-reviewer", "researcher")),
        ("writer", ("reviewer", "web-researcher")),
        ("product-owner", ()),
        ("memory-keeper", ()),
    }


def test_the_repository_names_who_brings_a_result_in_and_who_checks_it() -> None:
    """Neither has a remote or a way to spawn others."""
    catalog = read_catalog(SHIPPED)
    # The server begins it by itself, and no agent can name it.
    assert catalog.workflow("bring-together") is None
    workflow = catalog.workflow_of_server("bring-together")
    assert workflow is not None
    names = (workflow.lead, workflow.reviewer)
    assert names == ("integrator", "integration-reviewer")
    for name in names:
        kind = catalog.type(str(name))
        assert kind is not None
        assert (kind.workplace, kind.spawns) == ("own", ())
        assert (kind.network, kind.remote) == (True, False)


def test_the_repository_names_who_makes_a_request_to_merge() -> None:
    catalog = read_catalog(SHIPPED)
    workflow = catalog.workflow_of_server("request-to-merge")
    assert workflow is not None
    kind = catalog.type(workflow.lead)
    assert kind is not None
    assert (kind.name, kind.workplace) == ("request-writer", "own")
    # Its file names what it has in such a run. The remote comes from the project.
    assert (kind.tools, kind.keeps_work) == (("run_command",), False)
    assert (kind.network, kind.remote, kind.spawns) == (False, False, ())
    # Nobody can be asked then, and no other agent starts it.
    check = catalog.check_of(kind)
    assert check is not None
    assert not check.person
    assert not [one.name for one in catalog.types if kind.name in one.spawns]


def test_which_types_of_the_repository_reach_the_network() -> None:
    """A command with a network can send out what lies in the workplace."""
    types = read_catalog(SHIPPED).types
    assert len(types) == len(list((SHIPPED / "agent-types").glob("*.md")))
    assert {one.name for one in types if one.network} == {
        "architect",
        "builder",
        "engineer",
        "integration-reviewer",
        "integrator",
        "package-integrator",
        "repository-reviewer",
    }
    assert {one.name for one in types if one.remote} == {"architect", "engineer"}


def test_a_larger_model_is_spawned_in_three_places_alone() -> None:
    """It costs more, so a further type that wants one enters it."""
    names = [file.stem for file in (SHIPPED / "agent-types").glob("*.md")]
    types = [one for one in map(read_catalog(SHIPPED).type, names) if one]
    assert len(types) == len(names)
    larger = {one.name: one.model for one in types if one.model != "default"}
    assert larger == {
        "adviser": "sonnet",
        "coordinator": "opus",
        "repository-reviewer": "sonnet",
    }
    spawned = {
        (one.name, below) for one in types for below in one.spawns if below in larger
    }
    assert spawned == {
        ("architect", "adviser"),
        ("dispatcher", "repository-reviewer"),
        ("engineer", "adviser"),
    }


async def test_a_coordinator_works_with_no_remote(projects: Projects) -> None:
    project = replace(await projects.enter("parking"), coordinator="engineer")
    kind = coordinator_of(read_catalog(SHIPPED), project)
    assert (kind.name, kind.workplace, kind.remote) == ("engineer", "none", False)


async def test_a_coordinator_reads_nothing_from_outside(
    projects: Projects, folder: Path
) -> None:
    _write(folder, "other.md", *HEAD, "tools: [search_web, read_page, search_memory]")
    catalog = read_catalog(folder)
    project = replace(await projects.enter("parking"), coordinator="other")

    assert coordinator_of(catalog, project).tools == ("search_memory",)
    in_thread = first_type(catalog, "other", project)
    assert in_thread.tools == ("search_web", "read_page", "search_memory")


@pytest.mark.parametrize("papers", [(), ("docs",)])
async def test_the_researcher_reads_from_outside_in_a_thread_alone(
    projects: Projects, papers: tuple[str, ...]
) -> None:
    project = await projects.enter("parking")
    project = replace(project, coordinator="researcher", papers=papers)
    catalog = read_catalog(SHIPPED)

    assert "read_page" not in coordinator_of(catalog, project).tools
    assert "read_page" in first_type(catalog, "researcher", project).tools


def test_the_coordinator_of_the_repository_changes_no_repository() -> None:
    coordinator = read_catalog(SHIPPED).type("coordinator")
    assert coordinator is not None
    assert set(coordinator.tools) == CONSOLE_TOOLS | {
        "search_memory",
        "list_points",
        "read_point",
        "mark_point",
        "write_note",
        "change_point",
        "take_back_point",
        "take_in_point",
        "leave_points",
        "mark_out_of_date",
        "ask_about_point",
        "read_file",
        "list_folder",
        "list_project_files",
        "read_project_file",
        "save_text",
        "change_project_file",
    }
    assert coordinator.model == "opus"


def test_a_type_without_a_memory_names_no_tool_for_it(folder: Path) -> None:
    _write(folder, "other.md", *HEAD, "tools: [mark_point]", "memory: none")
    with pytest.raises(DescriptionError, match="mark_point and no memory"):
        read_catalog(folder)


def test_the_types_of_the_example_read_as_far_as_the_design_says() -> None:
    """Each one reads what its work needs, and most of them mark points."""
    catalog = read_catalog(SHIPPED)
    files = (SHIPPED / "agent-types").glob("*.md")
    types = {file.stem: catalog.type(file.stem) for file in files}
    reach = {name: kind.memory for name, kind in types.items() if kind is not None}
    assert reach == {
        "coordinator": "all",
        "dispatcher": "all",
        "architect": "all",
        "engineer": "all",
        "builder": "all",
        "package-integrator": "all",
        "integrator": "all",
        "integration-reviewer": "all",
        "repository-reviewer": "all",
        "part-reviewer": "parent",
        "reviewer": "all",
        "change-reviewer": "all",
        "reader": "parent",
        "researcher": "parent",
        "web-researcher": "own",
        "writer": "all",
        "product-owner": "all",
        "memory-keeper": "all",
        "adviser": "none",
        "chat-partner": "none",
        "directory-writer": "none",
        "request-writer": "none",
    }
    marks = {
        name for name, kind in types.items() if kind and "mark_point" in kind.tools
    }
    # A part-reviewer leaves its findings in files for the agent above it.
    # A chat belongs to no project, and so it has no memory. The writer of the directory
    # gives that back and nothing else. The writer of a request puts into words what was
    # confirmed. A dispatcher does not see the project, and it passes on what others
    # marked.
    silent = {
        "adviser",
        "chat-partner",
        "directory-writer",
        "dispatcher",
        "part-reviewer",
        "request-writer",
    }
    assert marks == reach.keys() - silent
    # Whoever spawns one that marks points reads these and decides on them.
    for kind in types.values():
        assert kind is not None
        gets_points = bool(marks & set(kind.spawns))
        for tool in ("read_child", "take_in_point", "leave_points", "set_outcome"):
            decides = kind.name == "coordinator" and tool.endswith(("_point", "points"))
            assert (tool in kind.tools) == (gets_points or decides)


PART = ["name: first", "description: For some.", "place: 1", "when: {}"]
OTHER = ["name: other", "description: For some.", "place: 2"]


def _write_part(folder: Path, name: str, *fields: str, body: str = "Do it.") -> None:
    (folder / "parts").mkdir(exist_ok=True)
    _write(folder, name, *fields, body=body, kind="parts")


def test_a_part_goes_to_the_types_that_it_fits_in_its_place(folder: Path) -> None:
    reads = "when: {tools: [read_file]}"
    copy = "when: {tools: [read_file], repository: true}"
    _write_part(folder, "a.md", *OTHER[:2], "place: 30", "when: {}", body="Last.")
    _write_part(folder, "b.md", *PART[:3], reads, body="Read.")
    _write_part(folder, "c.md", "name: copy", *OTHER[1:], copy, body="Copy.")
    catalog = read_catalog(folder)
    reader = catalog.type("reader")
    assert reader is not None
    assert catalog.parts_for(reader, repository=True) == "Read.\n\nCopy.\n\nLast."
    assert catalog.parts_for(reader, repository=False) == "Read.\n\nLast."
    assert catalog.parts_for(catalog.root, repository=True) == "Last."
    assert [(one.name, catalog.types_with(one)) for one in catalog.parts] == [
        ("first", ["reader"]),
        ("copy", ["reader"]),
        ("other", ["chat-partner", "coordinator", "dispatcher", "reader"]),
    ]


def test_the_parts_may_be_missing(folder: Path) -> None:
    catalog = read_catalog(folder)
    assert catalog.parts == []
    assert catalog.parts_for(catalog.root, repository=True) is None


@pytest.mark.parametrize(
    ("fields", "body", "sentence"),
    [
        (OTHER, "x", "The field when of the file parts/other.md is wrong"),
        ([*OTHER[:2], "when: {}"], "x", "The field place of"),
        ([*OTHER, "when: {}", "tools: []"], "x", "The field tools of"),
        ([*OTHER, "when: {tool: [read_file]}"], "x", "The field when.tool of"),
        ([*OTHER, "when: {tools: [shell]}"], "x", "The field when.tools of"),
        ([*OTHER, "when: {network: maybe}"], "x", "The field when.network of"),
        ([*OTHER, "when: {spawns: [writer]}"], "x", "names the unknown type writer"),
        ([*OTHER, "when: {}"], " ", "has a body that cannot be used"),
        ([PART[0], *OTHER[1:], "when: {}"], "x", "have the same name first"),
        ([*OTHER[:2], *PART[2:]], "x", "have the same place 1"),
    ],
)
def test_a_part_that_is_wrong_is_named(
    fields: list[str], body: str, sentence: str, folder: Path
) -> None:
    _write_part(folder, "first.md", *PART)
    _write_part(folder, "other.md", *fields, body=body)
    with pytest.raises(DescriptionError) as failure:
        read_catalog(folder)
    assert sentence in str(failure.value)
    assert "parts/other.md" in str(failure.value)


def test_parts_that_are_too_long_together_are_refused(folder: Path) -> None:
    _write_part(folder, "first.md", *PART, body="a" * 8_000)
    # Two line breaks stand between them.
    _write_part(folder, "other.md", *OTHER, "when: {}", body="a" * 7_998)
    assert len(read_catalog(folder).parts) == 2
    _write_part(folder, "other.md", *OTHER, "when: {}", body="a" * 7_999)
    with pytest.raises(DescriptionError, match="more than 16000 characters together"):
        read_catalog(folder)


def test_the_text_on_the_system_may_be_missing(folder: Path) -> None:
    assert read_catalog(folder).system is None
    file = folder / "system-prompt.md"
    file.write_text("---\ndescription: x\n---\n\nSo.\n", encoding="utf-8")
    assert read_catalog(folder).system == "So."


@pytest.mark.parametrize(
    ("text", "sentence"),
    [
        ("So.", "does not begin"),
        ("---\ndescription: x\nmodel: x\n---\nSo.", "The field model of the file"),
        ("---\ndescription: x\n---\n \n", "a body that cannot be used"),
        (f"---\ndescription: x\n---\n{'a' * 16_001}", "a body that cannot be used"),
    ],
    ids=["no head", "unknown field", "empty", "too long"],
)
def test_a_text_on_the_system_that_is_wrong_stops_the_start(
    folder: Path, text: str, sentence: str
) -> None:
    (folder / "system-prompt.md").write_text(text, encoding="utf-8")
    with pytest.raises(DescriptionError, match=sentence) as failure:
        read_catalog(folder)
    assert "system-prompt.md" in str(failure.value)
