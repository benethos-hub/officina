"""A skill is read from its folder, and an agent gets those that it may use."""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.skills import MAX_FILES
from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.event_data import (
    MissingNeeds,
    SkillLoadEndedData,
)
from benethos_officina_common.messaging.events import SkillLoadEnded
from benethos_officina_common.messaging.files import FILE_PART
from benethos_officina_common.messaging.skills import (
    LoadSkill,
    ReadSkillPart,
    SkillFile,
    SkillInList,
    SkillLoaded,
    SkillPartRead,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.users import Access, Role
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.skills import SkillLists
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.skills import Skill, Skills, in_a_list, read_skills
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.skills import SkillsOfAgents, skills_for

Work = Callable[[UUID], Awaitable[Any]]
HEAD = "name: letter\ndescription: Writes a letter."


def _write(folder: Path, head: str = HEAD, body: str = "Be kind.") -> Path:
    """Put a skill into a folder of skills and return its own folder."""
    skill = folder / "letter"
    (skill / "scripts").mkdir(parents=True)
    text = f"---\n{head}\n---\n\n{body}\n"
    (skill / "SKILL.md").write_text(text, encoding="utf-8")
    (skill / "scripts" / "make.py").write_bytes(b"print()\n")
    return skill


def _refused(folder: Path) -> str:
    skills = read_skills(folder)
    assert skills.every == ()
    return skills.refused["letter"]


def test_a_skill_is_read_with_all_its_files(tmp_path: Path) -> None:
    head = (
        f"{HEAD}\nlicense: MIT\nallowed-tools: Bash(git:*)\n"
        "compatibility: Needs an office program.\nmetadata:\n  author: somebody\n"
        "  version: 1.0\n  officina-programs: git  pandoc\n"
        "  officina-python-packages: python-docx\n  officina-network: true"
    )
    skill = _write(tmp_path, head, "Be kind.\n\n---\n\nSign it.")
    # What Git and Python leave behind is no part of it.
    for name in (".git", "scripts/__pycache__"):
        (skill / name).mkdir()
        (skill / name / "x").write_text("x")
    # In a second working copy this is a file.
    (skill / "scripts" / ".git").write_text("gitdir: x")
    (one,) = read_skills(tmp_path).every
    assert (one.name, one.description) == ("letter", "Writes a letter.")
    assert one.instructions == "Be kind.\n\n---\n\nSign it."
    assert one.compatibility == "Needs an office program."
    assert (one.programs, one.python_packages) == (("git", "pandoc"), ("python-docx",))
    assert one.network
    assert set(one.files) == {"SKILL.md", "scripts/make.py"}
    assert one.files["scripts/make.py"] == b"print()\n"


def test_a_folder_of_skills_can_be_missing(tmp_path: Path) -> None:
    skills = read_skills(tmp_path / "skills")
    assert (skills.every, skills.refused) == ((), {})


@pytest.mark.parametrize(
    ("head", "reason"),
    [
        ("name: other\ndescription: x", "Its name is other"),
        ("name: Letter\ndescription: x", "field name is wrong"),
        ("description: x", "field name is wrong"),
        ("name: letter", "field description is wrong"),
        (f"name: letter\ndescription: {'x' * 1025}", "field description is wrong"),
        (f"{HEAD}\nname: letter", "the field name stands twice."),
        (f"{HEAD}\nmetadata: words", "field metadata is wrong"),
        (
            f"{HEAD}\nmetadata:\n  officina-programs: --help",
            "field metadata officina-programs is wrong",
        ),
        (
            f"{HEAD}\nmetadata:\n  officina-network: perhaps",
            "field metadata officina-network is wrong",
        ),
        ("- a list", "holds no fields"),
        ("name: [", "is no YAML"),
        ("? [a, b]\n: c", "no plain name"),
    ],
)
def test_a_broken_head_is_refused_with_its_reason(
    head: str, reason: str, tmp_path: Path
) -> None:
    _write(tmp_path, head)
    assert reason in _refused(tmp_path)


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"Be kind.", "does not begin"),
        (b"---\nname: letter", "has no end"),
        (b"---\n\xff\n---\nx", "no text in UTF-8"),
        (f"---\n{HEAD}\n---\n".encode(), "holds no text"),
        (f"---\n{HEAD}\n---\n{'x' * 60_000}".encode(), "more than 60000"),
        (f"---\n{HEAD}\n---\n{'x' * 50_001}".encode(), "more than 50000"),
    ],
)
def test_a_broken_file_is_refused_with_its_reason(
    content: bytes, reason: str, tmp_path: Path
) -> None:
    (_write(tmp_path) / "SKILL.md").write_bytes(content)
    assert reason in _refused(tmp_path)


def test_a_folder_that_is_no_skill_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    skill = _write(tmp_path)
    monkeypatch.setattr("benethos_officina_server.domain.skills.MAX_SKILL", 100)
    (skill / "big").write_bytes(bytes(101))
    assert "more than 0 MB together" in _refused(tmp_path)
    (skill / "big").unlink()
    for number in range(MAX_FILES):
        (skill / f"{number}.txt").touch()
    assert f"more than {MAX_FILES} files" in _refused(tmp_path)
    (skill / "SKILL.md").unlink()
    for number in range(9):
        (skill / f"{number}.txt").unlink()
    assert "has no file SKILL.md" in _refused(tmp_path)


def test_a_skill_with_a_link_is_refused(tmp_path: Path) -> None:
    skill = _write(tmp_path)
    try:
        os.symlink(tmp_path, skill / "scripts" / "out", target_is_directory=True)
    except OSError:
        pytest.skip("this machine makes no links")
    assert _refused(tmp_path) == "out is a link."


def test_the_list_of_an_agent_has_a_limit() -> None:
    def skill(name: str, size: int) -> Skill:
        return Skill(name=name, description="x" * size, instructions="x")

    skills = [skill(f"skill-{number}", 1000) for number in range(10)]
    listed = in_a_list([*skills, skill("small", 5)])
    assert [one.name for one in listed] == [*(one.name for one in skills), "small"]
    left_out = [one.name for one in listed if one.description is None]
    # One that is short can still fit behind one that did not.
    assert left_out == ["skill-7", "skill-8", "skill-9"]
    size = sum(len(f"- {one.name}: {one.description or ''}\n") for one in listed)
    assert size <= 8_100


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """The types of the other tests. Two of them allow skills."""
    # One file of the skill travels in two parts.
    letter = Skill(
        name="letter",
        description="Writes a letter.",
        instructions="Be kind.",
        compatibility="Needs paper.",
        python_packages=("python-docx",),
        files={"SKILL.md": b"x", "a/big": bytes(FILE_PART) + b"end"},
    )
    table = Skill(name="table", description="Draws a table.", instructions="Draw.")
    allowed = {"dispatcher": "all", "reader": ("letter", "lost")}
    types = [
        one.model_copy(update={"skills": allowed.get(one.name, ())})
        for one in catalog.types
    ]
    skills = Skills([table, letter], {"broken": "It has no file SKILL.md."})
    return Catalog(types, skills=skills)


@pytest.fixture
def of_agents(database: Database, catalog: Catalog) -> SkillsOfAgents:
    return SkillsOfAgents(database, catalog)


def _names(briefing: Any) -> list[str]:
    return [one.name for one in briefing.skills]


@pytest.mark.parametrize(
    ("family", "names"),
    [("dispatcher", ["letter", "table"]), ("reader", ["letter"]), ("helper", [])],
    indirect=["family"],
)
async def test_without_a_project_the_type_decides(
    family: Any, names: list[str]
) -> None:
    assert _names(await family.begin(family.root)) == names


@pytest.mark.parametrize("network", [True, False])
async def test_a_skill_that_needs_a_network_is_for_agents_that_have_one(
    network: bool, database: Database, catalog: Catalog, user_id: UUID
) -> None:
    post = Skill(name="post", description="Sends.", instructions="Send.", network=True)
    allows_all = catalog.root.model_copy(update={"network": network})
    named = {"name": "reader", "skills": ("letter", "post")}
    names_it = allows_all.model_copy(update=named)
    skills = Skills([*catalog.skills.every, post])
    changed = Catalog([allows_all, names_it], skills=skills)
    for kind, others in ((allows_all, {"letter", "table"}), (names_it, {"letter"})):
        agent: Any = SimpleNamespace(type=kind)
        found = {one.name for one in skills_for(changed, agent, None)}
        assert found == others | ({"post"} if network else set())
    # A person sees the same.
    listed = await SkillLists(database, changed).every(by=user_id)
    types = {one.skill.name: one.types for one in listed.skills}
    assert types["post"] == (["dispatcher", "reader"] if network else [])
    # The skill is there, so no type names one that is missing.
    assert listed.missing == []


@pytest.fixture
def talks_with_skills(catalog: Catalog) -> Catalog:
    """The same types. The one of a chat allows every skill too."""
    partner = catalog.type("chat-partner")
    assert partner is not None
    others = [one for one in catalog.types if one is not partner]
    changed = partner.model_copy(update={"skills": "all"})
    return Catalog([*others, changed], skills=catalog.skills)


async def test_the_agent_of_a_chat_has_no_skills(
    talks_with_skills: Catalog,
    database: Database,
    live: Live,
    tasks: Tasks,
    work: Work,
    signed_in: Any,
) -> None:
    chats = Chats(database, live, tasks, talks_with_skills)
    chat = await chats.begin("Hello", by=signed_in.user_id)
    (run,) = await chats.runs(chat.id, by=signed_in.user_id)
    family = await work(run.id)
    assert _names(await family.begin(family.root)) == []


async def test_a_project_narrows_what_a_type_allows(
    projects: Projects, threads: Threads, work: Work, stored_runs: StoredRuns
) -> None:
    project = await projects.enter("lots")
    assert project.skills == "all"
    thread = await threads.open(project.id, "Count", None)
    family = await work(await threads.enter(thread.id, "a"))
    assert _names(await family.begin(family.root)) == ["letter", "table"]
    await projects.change(project.id, skills=("table", "lost"))
    briefing = await family.begin(family.root)
    listed = SkillInList(name="table", description="Draws a table.")
    assert briefing.skills == (listed,)
    # The type of the child allows another one.
    await family.spawn("1", "reader")
    child = next(
        one for one in await stored_runs.agents(family.run_id) if one.parent_id
    )
    assert _names(await family.begin(child.id)) == []


async def test_an_agent_loads_a_skill_and_reads_its_files(
    family: Any, of_agents: SkillsOfAgents
) -> None:
    asks = {"agent_id": family.root, "turn": family.turn_of(family.root)}
    loaded = await of_agents.load(LoadSkill(**asks, name="letter"))
    assert loaded == SkillLoaded(
        instructions="Be kind.",
        compatibility="Needs paper.",
        programs=(),
        python_packages=("python-docx",),
        files=(
            SkillFile(path="SKILL.md", size=1),
            SkillFile(path="a/big", size=FILE_PART + 3),
        ),
    )

    async def part(path: str, number: int) -> Any:
        request = ReadSkillPart(**asks, name="letter", path=path, number=number)
        return await of_agents.read_part(request)

    first, second = await part("a/big", 1), await part("a/big", 2)
    assert isinstance(first, SkillPartRead)
    assert (len(first.content), second.content) == (FILE_PART, b"end")
    for path, number in (("a/big", 3), ("a/none", 1), ("a", 1)):
        assert isinstance(await part(path, number), NotAllowed)
    late = asks | {"turn": asks["turn"] + 1}
    assert await of_agents.load(LoadSkill(**late, name="letter")) == TurnOver()
    nobody = asks | {"agent_id": uuid4()}
    assert await of_agents.load(LoadSkill(**nobody, name="letter")) == TurnOver()


@pytest.mark.parametrize("family", ["reader"], indirect=True)
async def test_a_skill_that_is_not_allowed_is_as_one_that_is_not_there(
    family: Any, of_agents: SkillsOfAgents
) -> None:
    asks = {"agent_id": family.root, "turn": family.turn_of(family.root)}
    for name in ("table", "nothing", "broken", "lost"):
        no = NotAllowed(reason=f"There is no skill {name} that you can use.")
        assert await of_agents.load(LoadSkill(**asks, name=name)) == no
        part = ReadSkillPart(**asks, name=name, path="SKILL.md", number=1)
        assert await of_agents.read_part(part) == no


async def test_a_person_sees_the_skills_and_what_is_wrong(api: AsyncClient) -> None:
    new = {"name": "lots", "skills": ["table", "gone"]}
    project = (await api.post("/api/projects", json=new)).json()
    assert project["skills"] == ["table", "gone"]
    found = (await api.get("/api/skills")).json()
    letter, table = found["skills"]
    assert letter == {
        "name": "letter",
        "description": "Writes a letter.",
        "compatibility": "Needs paper.",
        "programs": [],
        "python_packages": ["python-docx"],
        "files": 2,
        "size": FILE_PART + 4,
        "types": ["dispatcher", "reader"],
        "newest_load": None,
    }
    assert (table["name"], table["types"]) == ("table", ["dispatcher"])
    assert table["newest_load"] is None
    assert found["refused"] == [
        {"folder": "broken", "reason": "It has no file SKILL.md."}
    ]
    nowhere = {"type": None, "project_id": None, "project": None}
    assert found["missing"] == [
        nowhere | {"name": "lost", "type": "reader"},
        nowhere | {"name": "gone", "project_id": project["id"], "project": "lots"},
    ]
    url = f"/api/projects/{project['id']}"
    changed = await api.patch(url, json={"skills": "all"})
    assert changed.json()["skills"] == "all"
    changed = await api.patch(url, json={"skills": []})
    assert changed.json()["skills"] == []
    for wrong in (["Table"], ["table", "table"], "some", ["../table"]):
        assert (await api.patch(url, json={"skills": wrong})).status_code == 422


async def test_a_type_that_gets_no_skills_is_named_nowhere(
    database: Database, catalog: Catalog, user_id: UUID
) -> None:
    helper = catalog.type("helper")
    assert helper is not None
    allowed = {"skills": ("letter", "lost")}
    types = [
        one.model_copy(update=allowed) if one.name == "chat-partner" else one
        for one in catalog.types
    ]
    writer = helper.model_copy(update={"name": "directory-writer"} | allowed)
    changed = Catalog([*types, writer], skills=catalog.skills)
    found = await SkillLists(database, changed).every(by=user_id)
    named = {name for one in found.skills for name in one.types}
    assert named == {"dispatcher", "reader"}
    assert [(one.name, one.type) for one in found.missing] == [("lost", "reader")]


async def test_a_person_sees_how_the_newest_load_went(
    api: AsyncClient, working: Any, events: Events, make_event: Any
) -> None:
    run_id = await working()

    async def load(seq: int, skill: str, **data: Any) -> dict[str, Any]:
        frame = make_event(run_id, seq).model_dump(exclude={"kind", "data"})
        told = SkillLoadEndedData(call_id="a", skill=skill, **data)
        await events.take(SkillLoadEnded(**frame, data=told))
        (letter, _) = (await api.get("/api/skills")).json()["skills"]
        return letter["newest_load"]

    lacks = MissingNeeds(programs=(), python_packages=("python-docx",))
    newest = await load(1, "letter", loaded=False, missing=lacks)
    assert (newest["run_id"], newest["loaded"]) == (str(run_id), False)
    assert newest["missing"] == {"programs": [], "python_packages": ["python-docx"]}
    # Another skill and one that is gone change nothing here.
    for number, skill in enumerate(("table", "gone"), start=2):
        assert await load(number, skill, loaded=True, missing=None) == newest
    newest = await load(4, "letter", loaded=True, missing=None)
    assert (newest["loaded"], newest["missing"]) == (True, None)


async def test_the_newest_load_in_a_chat_is_for_who_reads_the_chat(
    api: AsyncClient,
    chats: Chats,
    work: Work,
    events: Events,
    database: Database,
    somebody: Any,
) -> None:
    """No agent of a chat has a skill today, so the test stores the load itself."""
    chat = await chats.begin("Heat pumps")
    (run,) = await chats.runs(chat.id)
    family = await work(run.id)
    told = SkillLoadEndedData(call_id="a", skill="letter", loaded=True, missing=None)
    await events.take(SkillLoadEnded(**family._frame(family.root), data=told))
    bo, cy = await somebody("Bo"), await somebody("Cy", Role.ADMINISTRATOR)
    async with database.transaction() as data:
        await data.chat_members.give(chat.id, bo.id, Access.READ)
    for page, load in ((api, str(run.id)), (bo.api, str(run.id)), (cy.api, None)):
        (letter, _) = (await page.get("/api/skills")).json()["skills"]
        newest = letter["newest_load"]
        assert (newest and newest["run_id"]) == load


def test_the_example_holds_the_skills_that_its_engineer_may_use() -> None:
    catalog = read_catalog(Path(__file__).resolve().parents[3] / "config")
    assert catalog.skills.refused == {}
    versions, review, word = catalog.skills.every
    assert (versions.name, versions.programs) == ("refresh-dependencies", ("git", "uv"))
    assert {"SKILL.md", "scripts/versions.py"} <= set(versions.files)
    assert (word.name, word.python_packages) == ("word-document", ("python-docx",))
    programs = {"scripts/make_document.py", "scripts/change_document.py"}
    assert {"SKILL.md", *programs} <= set(word.files)
    assert (review.name, review.programs) == ("review", ())
    engineer = catalog.type("engineer")
    assert engineer is not None
    assert engineer.skills == "all"
    assert all(catalog.skills.missing(one.skills) == [] for one in catalog.types)
    # A workflow leads to the skill, and its agent has the network that it needs.
    workflow = catalog.workflow("refresh-dependencies")
    assert workflow is not None
    assert (workflow.lead, engineer.network) == ("engineer", True)
    assert f"skill `{versions.name}`" in workflow.instructions
    assert [one.network for one in catalog.skills.every] == [True, False, False]
    # A writer may use every skill too, but its commands have no network.
    writer = catalog.type("writer")
    assert writer is not None
    assert (writer.skills, writer.network) == ("all", False)
    assert catalog.skills.for_type(engineer, "all") == [versions, review, word]
    assert catalog.skills.for_type(writer, "all") == [review, word]


def test_each_skill_of_the_example_names_its_licence() -> None:
    folder = Path(__file__).resolve().parents[3] / "config" / "skills"
    files = sorted(folder.glob("*/SKILL.md"))
    assert len(files) == 3
    for file in files:
        _, head, _ = file.read_text(encoding="utf-8").split("---\n", 2)
        assert "license: MIT" in head.splitlines(), file.parent.name
