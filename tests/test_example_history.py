"""The checks of the example let a look into the history of a repository pass."""

from __future__ import annotations

from pathlib import Path

import pytest

from benethos_officina_common.descriptions.checks import Check
from benethos_officina_server.domain.catalog import read_catalog
from benethos_officina_worker.commands.check import by_rules

CONFIG = Path(__file__).resolve().parent.parent / "config"


@pytest.fixture(scope="module", params=["changing", "reading"])
def check(request: pytest.FixtureRequest) -> Check:
    """Every agent with commands looks into the history in the same way."""
    (check,) = (one for one in read_catalog(CONFIG).checks if one.name == request.param)
    return check


@pytest.mark.parametrize(
    "command",
    [
        "git log --follow --oneline -- parking.py",
        'git log --since="2 weeks ago" --until=yesterday --stat',
        "git log --author='Kim Example' --reverse",
        'git log --format="%h %an %ad %s" --date=short -5',
        "git log --all --grep=fee -i",
        "git log -S FREE_MINUTES -p",
        "git log -S'FREE_MINUTES = 30' -- parking.py | head -40",
        "git log -L '/def fee/,+5:parking.py'",
        "git log -G CENTS parking.py",
        "git show -s --format=%ci HEAD~3",
        "git blame -L 1,20 parking.py",
        "git blame -w -C --date=short parking.py",
    ],
)
def test_a_look_into_the_history_needs_no_judge(check: Check, command: str) -> None:
    ruled = by_rules(check, command)
    assert ruled is not None
    assert ruled.decision == "allow"


@pytest.mark.parametrize(
    "command",
    [
        # These write a file or start a program.
        "git log --since=monday --output=parking.py",
        'git log --since="monday" --outp parking.py',
        "git log --grep=fee --ext-diff",
        "git log --author=Kim > parking.py",
        # This one takes no value behind a space. The next word is an option then.
        "git log --format --output=parking.py",
        "git log --pretty --output=parking.py",
        # A file can have the name of an option.
        "git log -S *",
        "git log --grep=fee *",
        "git blame *",
        # The shell works something out here, or a backslash hides the last quote.
        'git log --author="$(touch a)"',
        "git log --since=`date`",
        'git log --grep="a\\" --output=parking.py"',
        # It reads any file, and a rule cannot tell which one.
        "git blame --contents ../x parking.py",
    ],
)
def test_the_rule_for_the_history_has_no_way_around_it(
    check: Check, command: str
) -> None:
    assert by_rules(check, command) is None


def test_a_long_look_into_the_history_does_not_hold_up_the_rules(check: Check) -> None:
    for part in ("-S a ", '--since="a" ', "--grep=a", "-L 1,2:a ", "'a'b", "--all "):
        by_rules(check, "git log " + part * (8_000 // len(part)) + "--output=x")
