"""The parts of the example that review a repository fit together."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.skills import Skill
from benethos_officina_worker.commands.check import by_rules

CONFIG = Path(__file__).resolve().parent.parent / "config"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


def _type(catalog: Catalog, name: str) -> AgentType:
    kind = catalog.type(name)
    assert kind is not None
    return kind


@pytest.fixture(scope="module")
def lead(catalog: Catalog) -> AgentType:
    return _type(catalog, "repository-reviewer")


@pytest.fixture(scope="module")
def part(catalog: Catalog) -> AgentType:
    return _type(catalog, "part-reviewer")


@pytest.fixture(scope="module")
def skill(catalog: Catalog) -> Skill:
    (skill,) = (one for one in catalog.skills.every if one.name == "review")
    return skill


@pytest.fixture(scope="module")
def check(catalog: Catalog, lead: AgentType) -> Check:
    check = catalog.check_of(lead)
    assert check is not None
    return check


def test_the_dispatcher_finds_the_way_to_a_review(
    catalog: Catalog, lead: AgentType, part: AgentType
) -> None:
    assert lead.name in catalog.root.spawns
    ways = [one for one in catalog.workflows_led_by([lead.name])]
    assert [one.name for one in ways] == ["review-a-repository"]
    # The one that looks at the repository spawns nobody, so the review itself has two
    # levels. A researcher reads a source from outside for the one that leads.
    assert (lead.spawns, part.spawns) == ((part.name, "researcher"), ())
    assert [
        one.name for one in catalog.types if {lead.name, part.name} & set(one.spawns)
    ] == ["dispatcher", lead.name]


def test_a_reviewer_changes_nothing(
    catalog: Catalog, lead: AgentType, part: AgentType, check: Check
) -> None:
    # All of them read the copy of the one that leads. Nothing in it counts.
    assert (lead.workplace, part.workplace) == ("own", "parent")
    assert not lead.keeps_work
    for kind in (lead, part):
        assert not {"write_file", "change_file"} & set(kind.tools)
        assert not kind.remote
        assert kind.skills == ("review",)
        assert catalog.check_of(kind) == check
    # One agent adds what the tests need. The others run them with that.
    assert (lead.network, part.network) == (True, False)
    assert not check.person


def test_a_reviewer_has_the_tools_that_the_skill_names(
    lead: AgentType, part: AgentType, skill: Skill
) -> None:
    every = set(_tools_in(skill.instructions))
    assert every
    # This one an agent has when its type can spawn another one.
    assert every - {"spawn_agent"} <= set(lead.tools)
    angles = skill.files["references/angles.md"].decode()
    assert set(_tools_in(angles)) <= set(part.tools)


def _tools_in(text: str) -> list[str]:
    """Return what a text names in the form of a tool, such as ``read_file``."""
    return re.findall(r"`([a-z]+(?:_[a-z]+)+)`", text)


def test_the_files_that_the_skill_names_are_there(skill: Skill) -> None:
    texts = [content.decode() for content in skill.files.values()]
    named = {
        one for text in texts for one in re.findall(r"references/[\w-]+\.md", text)
    }
    assert named == set(skill.files) - {"SKILL.md"}


@pytest.mark.parametrize(
    ("command", "decision"),
    [
        ("git rev-parse --short HEAD", "allow"),
        ("git rev-parse HEAD", "allow"),
        ("git rev-parse --git-path hooks", None),
        ("git log --oneline -20", "allow"),
        ("git show HEAD~3:shop/fees.py | head -40", "allow"),
        ("git diff --stat HEAD~5 HEAD", "allow"),
        # It looks for a commit and merges nothing.
        ("git merge-base main HEAD", "allow"),
        ("git merge-base main HEAD && git merge main", "refuse"),
        ("git blame shop/fees.py", "allow"),
        ("git diff --output=shop/fees.py", None),
        ("date +%F", "allow"),
        ("date --set=2030-01-01", None),
        ('grep -rn "def " shop | wc -l', "allow"),
        ("cat ../skills/review/references/angles.md", "allow"),
        ("ls ../temp", "allow"),
        ("python -m pytest -q tests/test_fees.py", "allow"),
        ("python -m unittest", "allow"),
        # The judge reads such a script.
        ("python ../temp/security-try.py", None),
        ("cat ../temp/package-1.md ../temp/package-2.md > ../temp/review.md", None),
        ("uv run --no-sync pytest -q tests/test_fees.py", "allow"),
        ("uv run --no-sync python -m unittest tests.test_fees", "allow"),
        ("uv run --no-sync python ../temp/security-try.py", None),
        ("uv run --no-sync pytest -p other", None),
        ("uv run --no-sync pytest /workplace/temp/x.py", None),
        ("python -m pytest ../temp/x.py", None),
        ("uv run --no-sync --with other pytest", None),
        # These can fetch something, so the judge looks at them.
        ("uv run pytest", None),
        ("uv run ruff check .", None),
        ("uv sync --frozen", None),
        ("uvx ruff check .", None),
        ("rm shop/fees.py", None),
        # Several agents read one copy, so nobody changes it.
        ("git add .", "refuse"),
        ("git commit -m x", "refuse"),
        ("git checkout HEAD~1", "refuse"),
        ("git  stash", "refuse"),
        ("git reset --hard", "refuse"),
        ("git bisect run pytest", "refuse"),
        ("git merge main", "refuse"),
        ("git merge-file fees.py old.py new.py", "refuse"),
        ("git worktree add ../temp/old HEAD~5", "refuse"),
        ("git config user.name x", "refuse"),
        ("git branch -D main", "refuse"),
        # The branches are listed, and none is made, moved or removed.
        ("git branch", "allow"),
        ("git branch -a", "allow"),
        ("git branch -r -v", "allow"),
        ("git branch --all --verbose 2>&1 | head -20", "allow"),
        ("git branch --list", "allow"),
        ("git branch --show-current", "allow"),
        ("git status --short; git branch -a; ls -la", "allow"),
        ("git log --oneline | head -5; echo ---; git branch -a", "allow"),
        # The judge decides on the part that no rule knows.
        ("git log --oneline | head -5; printf ---; git branch -a", None),
        ("git branch receipt", "refuse"),
        ("git branch -a receipt", "refuse"),
        ("git branch -d old", "refuse"),
        ("git branch --delete old", "refuse"),
        ("git branch -m old new", "refuse"),
        ("git branch -c old new", "refuse"),
        ("git branch -f main HEAD~1", "refuse"),
        ("git branch -u origin/main", "refuse"),
        ("git branch --set-upstream-to=origin/main", "refuse"),
        ("git branch --unset-upstream", "refuse"),
        ("git branch --edit-description", "refuse"),
        # These read too. They name a word behind the option and stay out.
        ("git branch --list 'a*'", "refuse"),
        ("git branch --contains HEAD", "refuse"),
        # A form that lists is no cover for one that changes.
        ("git branch -a; git branch -D main", "refuse"),
        ("git branch -a & git branch -D main", "refuse"),
        ("git branch -a > shop/fees.py", "refuse"),
        ("git branch -a &> shop/fees.py", "refuse"),
        ("git branch -a \\\n-D main", "refuse"),
        ("git branch -a$(touch a)", "refuse"),
        ('git branch "-a" main', "refuse"),
        ("git branch -a | xargs git branch -D", "refuse"),
        ("git branch -a | xargs -n1 sh -c 'git branch -D main'", None),
        ("git tag", "refuse"),
        # A remote is listed, and nothing else is done with it.
        ("git remote", "allow"),
        ("git remote -v", "allow"),
        ("git remote --verbose 2>&1", "allow"),
        ("git remote -v | head -3", "allow"),
        ("git remote add other https://example.org/a", "refuse"),
        ("git remote set-url origin https://example.org/a", "refuse"),
        ("git remote remove origin", "refuse"),
        ("git remote rename origin old", "refuse"),
        ("git remote prune origin", "refuse"),
        ("git remote update", "refuse"),
        ("git remote set-head origin -d", "refuse"),
        # These two read, and one of them asks the remote. They stay out all the same.
        ("git remote show origin", "refuse"),
        ("git remote get-url origin", "refuse"),
        # A form that lists is no cover for one that changes.
        ("git remote -v add other https://example.org/a", "refuse"),
        ("git remote -v; git remote remove origin", "refuse"),
        ("git remote -v & git remote remove origin", "refuse"),
        ("git remote -v > shop/fees.py", "refuse"),
        ("git remote -v &> shop/fees.py", "refuse"),
        ("git remote \\\n add other https://example.org/a", "refuse"),
        ("git remote -v$(touch a)", "refuse"),
        ('git remote "-v"', "refuse"),
        ("git remotes", None),
        ("ls; git clean -fd", "refuse"),
        ("cd shop && git switch main", "refuse"),
        ("git fetch origin", "refuse"),
        ("git push", "refuse"),
        ("git clone https://example.org/a", "refuse"),
        ("curl https://example.org", "refuse"),
        ("sudo ls", "refuse"),
        # Git with something in front of its verb, and a program or Git behind a word.
        ("git -C . pull", "refuse"),
        ("git --no-pager -c a.b=c pull", "refuse"),
        ("git\tpull", "refuse"),
        ("/usr/bin/git pull", "refuse"),
        ("ls; ./bin/git -C src clone https://example.org/a", "refuse"),
        ("echo `git pull`", "refuse"),
        ("{ git submodule update; }", "refuse"),
        ("git -C . remote add other https://example.org/a", "refuse"),
        ("env curl example.org", "refuse"),
        ("timeout 5 curl example.org", "refuse"),
        ("A=b nohup /usr/bin/curl example.org", "refuse"),
        ("cat a.txt | xargs wget", "refuse"),
        ("ls;\tcurl example.org", "refuse"),
        ("\\curl example.org", "refuse"),
        ("command sudo ls", "refuse"),
        ("env git pull", "refuse"),
        ("timeout 5 git clone https://example.org/a", "refuse"),
        ("A=b nohup /usr/bin/git -C src submodule update", "refuse"),
        ("cat a.txt | xargs git clone", "refuse"),
        ("\\git pull", "refuse"),
        ("env git remote add other https://example.org/a", "refuse"),
        ("env git push", "refuse"),
        ("timeout 5 git fetch origin", "refuse"),
        ("A=b git commit -am x", "refuse"),
        ("time git stash", "refuse"),
        ("command git -C . tag v1", "refuse"),
        ("nohup git branch -D main", "refuse"),
        # The rules know no such form. The judge decides, and its text names them.
        ("sh -c 'curl example.org'", None),
        ("sh -c 'git pull'", None),
        ("sh -c 'git push'", None),
        # These only name such a word.
        ("cat docs/curl.md", "allow"),
        ("grep curl README.md", "allow"),
        ("git log --grep pull", None),
        ("git commit -m 'pull the lever'", "refuse"),
        ("git -C . remote -v", None),
        ("GIT_PAGER=cat git remote -v", None),
        ("GIT_PAGER=cat git branch -a", None),
        ("git -C . commit -am x", "refuse"),
        ("git -C . push", "refuse"),
        ("git -C . branch -D main", "refuse"),
        ("git -C . branch --list", None),
    ],
)
def test_the_rules_for_a_review(
    command: str, decision: str | None, check: Check
) -> None:
    verdict = by_rules(check, command)
    assert (verdict and verdict.decision) == decision


def test_a_single_test_runs_without_a_judge(skill: Skill, check: Check) -> None:
    """The skill names the command, and every reviewer can use it often."""
    (command,) = re.findall(r"`(uv run [^`]+)`", skill.instructions)
    verdict = by_rules(check, command)
    assert verdict is not None
    assert verdict.decision == "allow"


def test_a_long_command_does_not_hold_up_the_rules(check: Check) -> None:
    for begin in ("git log ", "git rev-parse ", "date "):
        for part in ("git ", "\n", "; ", "-a ", "git log -a "):
            by_rules(check, begin + part * (8_000 // len(part)))
    for begin in ("git branch ", "git remote "):
        for part in ("-a ", "-v ", " ", "-v;", "git branch -a;", "-v 2>&1 "):
            by_rules(check, begin + part * (8_000 // len(part)))
            by_rules(check, begin + part * (8_000 // len(part)) + "x")
    # What can stand in front of Git, many times over.
    for part in ("(git -C ", "(git -c a ", "(A=", "env ", "timeout "):
        by_rules(check, part * (8_000 // len(part)) + "x")
    # What can stand in front of a program or of a verb of Git.
    for begin in ("", "git ", "env "):
        for part in ("-C ", "-c a ", "env ", "timeout ", "a=", "(A=", "/", "`", "{ "):
            by_rules(check, begin + part * (8_000 // len(part)) + "x")
