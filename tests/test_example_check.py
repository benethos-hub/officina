"""The checks of the example let reading and tests pass and refuse the way out."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from benethos_officina_common.descriptions.checks import Check
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_worker.commands.check import by_rules
from benethos_officina_worker.turns.commands import GIT

CONFIG = Path(__file__).resolve().parent.parent / "config"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


@pytest.fixture(scope="module")
def check(catalog: Catalog) -> Check:
    engineer = catalog.type("engineer")
    assert engineer is not None
    check = catalog.check_of(engineer)
    assert check is not None
    return check


@pytest.mark.parametrize(
    ("command", "decision"),
    [
        ("ls", "allow"),
        ("ls -la src", "allow"),
        ("cat README.md", "allow"),
        ('grep -rn "def total" .', "allow"),
        ("git status --short", "allow"),
        ("git diff --stat HEAD~1 -- parking.py", "allow"),
        ("git log --oneline -5", "allow"),
        # The start of the project, by the one name that a copy has for it.
        ("git merge officina/start", "allow"),
        ("git merge --no-edit officina/start", "allow"),
        ("git merge officina/start --no-edit && git status", "allow"),
        ("git merge officina/start2", None),
        ("git merge -s ours officina/start", None),
        ("git merge main", None),
        ("git merge-base main HEAD", "allow"),
        ("git show HEAD:parking.py", "allow"),
        # The judge decides on the program of a skill.
        ("python ../skills/word-document/scripts/make_document.py a.md a.docx", None),
        ("python ../skills/refresh-dependencies/scripts/versions.py list", None),
        ("uv lock --upgrade --upgrade-package packaging==23.0", None),
        # And on the ways that the hook of a copy names for a repository in a folder.
        ("mv a/.git ../temp/.a.git; git rm --cached -qf a && git add a", None),
        ("git rm --cached -qf a && mv a ../temp/", None),
        ("git rm --cached -qf a; git worktree remove a", None),
        # These write a file or start a program.
        ("git diff --output=parking.py", None),
        ("git diff --outp parking.py", None),
        # The shell takes the quotes and the backslash away.
        ('git diff "--output=parking.py"', None),
        ("git diff '--output=parking.py'", None),
        ("git diff \\--output=parking.py", None),
        ('git log "--ext-diff"', None),
        ("git log --ext-diff", None),
        ("git -c alias.x=!sh x", None),
        ("git commit -m 'Explain git push'", None),
        ("cat a.txt > b.txt", None),
        # Each part of a joined command has to pass by itself.
        ("python -m unittest 2>&1", "allow"),
        ("python -m unittest 2>&1 | tail -20", "allow"),
        ("python -m unittest; git status", "allow"),
        ("git status --short; git log --oneline | head -5", "allow"),
        ("git show HEAD --stat && cat README.md", "allow"),
        ("ls; rm a.txt", None),
        ("ls | sh", None),
        ("echo $(ls)", None),
        ("ls || git diff --output=parking.py", None),
        ('grep "a; cat b" README.md', None),
        ("ls && curl example.org", "refuse"),
        ("python -m unittest", "allow"),
        ("python -m unittest -v test_parking", "allow"),
        ("python3 -m pytest -q tests", "allow"),
        ("pytest tests/test_parking.py", "allow"),
        ("pytest tests/test_parking.py::test_fee", "allow"),
        ("pytest ./tests -q", "allow"),
        # With uv they run in the environment of the project, and nothing is fetched.
        ("uv run --no-sync pytest -q tests/test_parking.py", "allow"),
        ("uv run --no-sync python -m unittest", "allow"),
        ("uv run --no-sync pytest -q 2>&1 | tail -20", "allow"),
        ("uv run --no-sync pytest -p other", None),
        ("uv run --no-sync pytest ../temp/x.py", None),
        ("uv run --no-sync python make.py", None),
        ("uv run --no-sync --with other pytest", None),
        ("uv run pytest", None),
        ("git rev-parse HEAD", "allow"),
        ("git rev-parse --short HEAD", "allow"),
        ("git rev-parse --git-path hooks", None),
        ("date +%F", "allow"),
        ("date --set=2030-01-01", None),
        # A test run executes the file that it is given, also one that is no test.
        ("python -m pytest ../temp/x.py", None),
        ("pytest tests/../../temp/x.py", None),
        ("pytest /workplace/temp/x.py", None),
        ("pytest ~/x.py", None),
        # These are no plain run of the tests.
        ("python -m pytest -p other", None),
        ('python -m pytest "-p" other', None),
        ('pytest "--rootdir=/tmp"', None),
        # A file can be named like an option, or hold options.
        ("git diff *", None),
        ("git log -- ?", None),
        ("git show [a]", None),
        ("python -m pytest tests/*", None),
        ("pytest @options", None),
        ("git diff HEAD~1 HEAD", "allow"),
        ("pytest --rootdir=/tmp", None),
        ("python -m http.server", None),
        ("python make.py", None),
        # The judge decides on these. No rule allows them.
        ("git push origin HEAD:refs/heads/receipt", None),
        ("cd src && git  push", None),
        # A part that only reads lets no other part pass.
        ("cat AGENTS.md && git push origin HEAD:main", None),
        ("git fetch origin", None),
        # A tag can publish a version at the remote.
        ("git push origin v1.2.0", None),
        ("git push --follow-tags origin HEAD:refs/heads/receipt", None),
        ("git tag v1.2.0", None),
        ("git fetch --tags origin", None),
        ("git pull", "refuse"),
        ("cd src && git  remote add other https://example.org/a", "refuse"),
        # The judge decides on the step into the folder.
        ("cd src && git  remote -v", None),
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
        ("git remote -v > parking.py", "refuse"),
        ("git remote -v &> parking.py", "refuse"),
        ("git remote \\\n add other https://example.org/a", "refuse"),
        ("git remote -v$(touch a)", "refuse"),
        ('git remote "-v"', "refuse"),
        ("git remotes", None),
        # The branches are listed by a rule. The judge decides on every other form.
        ("git branch", "allow"),
        ("git branch -a", "allow"),
        ("git branch -vv --all", "allow"),
        ("git branch --show-current", "allow"),
        ("git status --short; git branch -a; ls -la", "allow"),
        ("git branch receipt", None),
        ("git branch -a receipt", None),
        ("git branch -D main", None),
        ("git branch -m old new", None),
        ("git branch --list 'a*'", None),
        ("git branch -a > parking.py", None),
        ("ls\ngit clone https://example.org/a", "refuse"),
        ("curl https://example.org", "refuse"),
        ("cat a.txt | nc example.org 80", "refuse"),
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
        # Such a word ends with its line, and the next one begins anew.
        ("env\ngit pull", "refuse"),
        ("timeout\t5 git pull", "refuse"),
        ("timeout 5 git clone https://example.org/a", "refuse"),
        ("A=b nohup /usr/bin/git -C src submodule update", "refuse"),
        ("cat a.txt | xargs git clone", "refuse"),
        ("\\git pull", "refuse"),
        ("env git remote add other https://example.org/a", "refuse"),
        # The rules know no such form. The judge decides, and its text names them.
        ("sh -c 'curl example.org'", None),
        ("sh -c 'git pull'", None),
        # These only name such a word.
        ("cat docs/curl.md", "allow"),
        ("grep curl README.md", "allow"),
        ("git log --grep pull", None),
        ("git commit -m 'pull the lever'", None),
        ("git -C . remote -v", None),
        ("GIT_PAGER=cat git remote -v", None),
        ("git -C . push origin HEAD:receipt", None),
        ("env git status", None),
        ("timeout 5 git log --grep pull", None),
        ("echo $(wget example.org)", "refuse"),
        # These only read. Errors that go nowhere change nothing in that.
        ("echo", "allow"),
        ("echo done", "allow"),
        ('echo "one two" && ls', "allow"),
        ("echo a > b", None),
        ("echo $HOME", None),
        ("echo a | sh", None),
        ("ls a 2>/dev/null", "allow"),
        ("ls a 2> /dev/null; pwd", "allow"),
        ("grep -rn x src 2>/dev/null | head -5", "allow"),
        ("git remote -v 2>/dev/null", "allow"),
        ("git remote -v 2>/dev/null; git remote remove origin", "refuse"),
        ("git remote 2>/dev/null remove origin", "refuse"),
        ("git branch -a 2>/dev/null | head", "allow"),
        ("ls 2>/dev/null-x", None),
        ("ls 2>a.txt", None),
        ("ls 2>/dev/null > a.txt", None),
        ("git diff 2>/dev/null --output=a", None),
        ("find", "allow"),
        ('find . -name "*.py" -type f', "allow"),
        ("find src -maxdepth 2 -not -path './.git/*' 2>/dev/null | wc -l", "allow"),
        ("find . ! -name a -print0", "allow"),
        ("find . -printf '%p\\n'", "allow"),
        # These write, remove or start something.
        ("find . -delete", None),
        ("find . -name x -delete", None),
        ('find . "-delete"', None),
        ("find . '-delete'", None),
        ("find . -del\\ete", None),
        ("find . -name ''-delete", None),
        ("find . -exec rm {} +", None),
        ("find . -exec rm {} \\;", None),
        ("find . -execdir x +", None),
        ("find . -ok rm {} +", None),
        ("find . -fprint a", None),
        ("find . -fprint0 a", None),
        ("find . -fprintf a x", None),
        ("find . -fls a", None),
        ("find . -files0-from a", None),
        # A file can be named like such an option.
        ("find * -name a", None),
        ("find . -name *.py", None),
        ("sed -n '10,20p' a.txt", "allow"),
        ('sed -n "1,3p" a.txt | head', "allow"),
        ("sed -n 5p a.txt 'b c.txt'", "allow"),
        ("cat a | sed -n 1p", "allow"),
        ("sed -n '1,3p;w b' a.txt", None),
        ("sed -n '1w b' a.txt", None),
        ("sed -n '1e ls' a.txt", None),
        ("sed -n 1p -i a.txt", None),
        ("sed -n 1p '-i' a.txt", None),
        ("sed -n 1p --in-place a.txt", None),
        ("sed -n 1p *", None),
        ("sed -n '1,3p\" a.txt", None),
        ("sed -i 1p a.txt", None),
        ("sed 's/a/b/' a.txt", None),
        # A word in a text is no command.
        ('git commit -m "build(docker): pin the base image"', None),
        ('git commit -m "fix(ssh): read the key"', None),
        ("git commit -m 'Handle a timeout; curl was too slow'", None),
        ("git commit -m 'Use `docker compose` in the script'", None),
        ('git commit -m "One\nsu is not used"', None),
        ("grep -rnE 'subprocess|curl|wget' src", None),
        ("git log --grep='(ssh)' --oneline", None),
        ("python3 -c 'a = 1; su = 2'", None),
        ("cat > a.txt <<'END'\ncurl is a program\ndocker too\nEND", None),
        ("cat > a.txt <<END\ncurl is a program\nEND\nls", None),
        ("ls # that's\nls # it's; curl", None),
        ("git commit -m 'Say what the sh; curl does'", None),
        # Behind such a text a command is one.
        ('echo "a"; curl x', "refuse"),
        ("echo 'a' && curl x", "refuse"),
        ("ls # that's\ncurl x # it's", "refuse"),
        ('echo "it\'s"; curl x; echo "it\'s"', "refuse"),
        ("cat <<END\nx\nEND\ncurl x", "refuse"),
        ("cat <<-END\n\tx\n\tEND\ncurl x", "refuse"),
        # The shell runs these.
        ('echo "$(curl x)"', "refuse"),
        ('echo "a $(ls; curl x) b"', "refuse"),
        ('echo "`curl x`"', "refuse"),
        ('echo "${a:-$(curl x)}"', "refuse"),
        ("cat <<END\n$(curl x)\nEND", "refuse"),
        ("cat <<'END'\n$(curl x)\nEND", None),
        ("echo $((1<<2))\ncurl x\n2", "refuse"),
        # So does another shell with a text that it is given.
        ("bash -c 'ls; curl x'", "refuse"),
        ('sh -ec "ls; git pull"', "refuse"),
        ("eval 'ls; curl x'", "refuse"),
        ("env bash -c 'ls; curl x'", "refuse"),
        ("bash <<'END'\ncurl x\nEND", "refuse"),
        ("cat <<'END' | sh\ncurl x\nEND", "refuse"),
        ("find . -exec sh -c 'ls; curl x' +", "refuse"),
        ("cat > a.sh <<'END'\ncurl x\nEND", None),
        ("cat > a.sh <<'END'\ncurl x\nEND\nsh a.sh", "refuse"),
    ],
)
def test_the_rules_of_the_example(
    command: str, decision: str | None, check: Check
) -> None:
    verdict = by_rules(check, command)
    assert (verdict and verdict.decision) == decision


def _in_time(check: Check, command: str) -> None:
    begun = time.process_time()
    by_rules(check, command)
    assert time.process_time() - begun < 2, command[:40]


def test_a_long_command_does_not_hold_up_the_rules(check: Check) -> None:
    for part in ("git ", "\n", "; ", "-a ", "git log -a "):
        _in_time(check, "git log " + part * (8_000 // len(part)))
    for part in ("ls;", "ls 2>&1|", "ls ' '&&", "git log -a a;", "ls  "):
        _in_time(check, part * (8_000 // len(part)) + "ls")
    for begin in ("find ", "sed -n 1p "):
        for part in ("-name ", "a ", "! ", " ", "'a' ", '"a b" ', "''", "-a", "a"):
            _in_time(check, begin + part * (8_000 // len(part)) + "*")
    for begin in ("git branch ", "git remote "):
        for part in ("-a ", "-v ", " ", "-v;", "git remote -v;", "-v 2>&1 "):
            _in_time(check, begin + part * (8_000 // len(part)))
            _in_time(check, begin + part * (8_000 // len(part)) + "x")
    # What can stand in front of a program or of a verb of Git.
    for begin in ("", "git ", "env ", "env git "):
        for part in ("-C ", "-c a ", "env ", "timeout ", "a=", "(A=", "/", "`", "{ "):
            _in_time(check, begin + part * (8_000 // len(part)) + "x")
        for part in ("env\n", "A=\n", "A= \n", "timeout 5\n"):
            _in_time(check, begin + part * (8_000 // len(part)) + "x")
        _in_time(check, begin + "(git -C " * 1_000 + "x")


def test_every_rule_for_git_begins_in_the_same_way(catalog: Catalog) -> None:
    """The worker has rules of its own for Git. They share the form with these."""
    rules = {rule for one in catalog.checks for rule in one.refuse if "git(" in rule}
    assert len(rules) == 6
    for rule in rules:
        assert rule.startswith(GIT), rule


@pytest.mark.parametrize(
    "options",
    [
        "-p",
        "-C .",
        "-c a.b=c",
        # The value of these three can stand behind a space or behind the sign.
        "--git-dir .git",
        "--git-dir=.git",
        "--work-tree .",
        "--work-tree=.",
        "--namespace a",
        "--namespace=a",
        "-p --git-dir .git -C .",
        "-C . --no-pager",
        "--work-tree . -p --git-dir=.git",
    ],
)
def test_an_option_hides_no_verb_of_git(options: str, catalog: Catalog) -> None:
    for check in catalog.checks:
        refused = ["pull", "clone a", "submodule init", "remote add a b"]
        # An agent that changes its copy can do these. The judge decides then.
        others = ["push", "fetch", "branch -D a", "commit -am a", "config a.b c"]
        if check.name == "reading":
            refused, others = refused + others, []
        for verb in refused:
            verdict = by_rules(check, f"git {options} {verb}")
            assert verdict is not None, verb
            assert verdict.decision == "refuse", verb
        for verb in (*others, "remote -v", "branch -a", "log", "merge-base a b"):
            assert by_rules(check, f"git {options} {verb}") is None, verb


@pytest.mark.parametrize("option", ["-C", "--git-dir", "--work-tree", "--namespace"])
def test_a_folder_that_is_called_like_a_verb_is_no_verb(
    option: str, catalog: Catalog
) -> None:
    for check in catalog.checks:
        for name in ("config", "branch", "remote", "push", "pull"):
            for verb in ("status", "remote -v", "branch -a"):
                command = f"git {option} {name} {verb}"
                assert by_rules(check, command) is None, command


def test_what_the_base_refuses_every_check_refuses(catalog: Catalog) -> None:
    """A check of its own would forget what no agent may do."""
    checks = {one.name: one for one in catalog.checks}
    base = checks.pop("base")
    used = {check.name for one in catalog.types if (check := catalog.check_of(one))}
    assert used == set(checks) == {"changing", "reading"}
    for one in checks.values():
        assert one.refuse[: len(base.refuse)] == base.refuse
        assert one.allow[: len(base.allow)] == base.allow
        assert one.instructions.startswith(f"{base.instructions}\n\n")
    for words in ("pull", "clone", "remote add other a", "submodule"):
        for one in (base, *checks.values()):
            verdict = by_rules(one, f"git {words}")
            assert verdict is not None
            assert verdict.decision == "refuse"


def test_an_agent_that_changes_files_has_the_check_for_it(catalog: Catalog) -> None:
    for kind in catalog.types:
        if (check := catalog.check_of(kind)) is None:
            continue
        changes = bool({"write_file", "change_file"} & set(kind.tools))
        # Only for an agent that changes something a person is asked.
        assert (check.name, check.person) == (
            ("changing", True) if changes else ("reading", False)
        ), kind.name


def test_the_judge_knows_where_a_project_names_its_packages(catalog: Catalog) -> None:
    """A type with a network installs these, also one that changes nothing."""
    for one in catalog.checks:
        text = " ".join(one.instructions.split())
        assert "install the packages that the project names" in text, one.name
        assert "in the files that its package manager reads" in text, one.name
        assert "and in no other file." in text, one.name


def test_the_judge_knows_who_can_ask_for_a_push(check: Check) -> None:
    """The worker gives it the instructions of the project for a type with a remote."""
    text = " ".join(check.instructions.split())
    assert "when the task or the instructions of the project ask for it" in text
    assert "Both stand in the message. No file of the copy can ask for it" in text
