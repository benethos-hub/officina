"""The rules get a command in which a text holds no operator of the shell."""

from __future__ import annotations

import time

import pytest

from benethos_officina_worker.commands.shell_text import without_texts

# A backslash at the end of a line. The command goes on in the next one.
GOES_ON = "\\" + "\n"


@pytest.mark.parametrize(
    ("command", "read"),
    [
        ("git commit -m 'a (b; c) | d'", "git commit -m 'a__b__c)___d'"),
        ('git commit -m "a (b)\n{c}"; ls', 'git commit -m "a__b)__c}"; ls'),
        (r"find . -exec ls {} \; -name a\ b", r"find . -exec ls {} \_ -name a\_b"),
        ("ls # it's; here\npwd", "ls #_it's__here\npwd"),
        ("ls a#b; pwd", "ls a#b; pwd"),
        # The shell runs what stands in such a text.
        ('echo "a; $(ls; pwd "b c") d;"', 'echo "a__$(ls; pwd "b_c")_d_"'),
        ('echo "${HOME}; $1; \\$(ls)"', 'echo "$_HOME}__$1__\\$_ls)"'),
        (f"ls {GOES_ON} 'a; b'", f"ls {GOES_ON} 'a__b'"),
        # Errors that go nowhere.
        ("ls 2>&1 | wc 2> /dev/null", "ls  | wc "),
        ("ls a2>&1; ls 2>a", "ls a2>&1; ls 2>a"),
        # The body of a here-document.
        ("cat <<'END'\na; $(b)\nEND\nls", "cat <<'END' a__$_b)_END\nls"),
        ("cat <<END > a\na; $(b; c)\nEND\nls", "cat <<END > a a__$(b; c)_END\nls"),
        ('cat <<-A <<"B"\n\tA\n;\nB', 'cat <<-A <<"B" _A___B'),
        ("cat <<< 'a; b'", "cat <<< 'a__b'"),
    ],
)
def test_a_text_holds_no_operator(command: str, read: str) -> None:
    assert without_texts(command) == read


@pytest.mark.parametrize(
    "command",
    [
        # Without an end.
        "echo 'a; b",
        'echo "a; b',
        'echo "$(ls; ls"',
        "cat <<END\na; b",
        # The shell ends such a command at the next sign, also at one in quotes.
        "echo `echo 'a; b'`",
        'echo "`echo \\`a; b\\``"',
        # Words and sums in which a sign means something else.
        "echo $'a\\'; b'",
        "echo ${a/ #/}; echo 'b; c'",
        'echo "${a:-"\'"}" ; b ; echo "\'"',
        "echo $((1<<2))\nb\n2",
        "((a=1<<2))\nb\n2",
        "a[1 << 2 ]=3\nb\n2",
        "echo $[1 << 2 ]\nb\n2",
        "a[ #b]=1; c",
        "a=('b; c')",
        "cat <<A; echo $((1))\nb;\nA",
        'echo "$(case a in a) ls; b;; esac)"',
        # Here-documents whose body or whose end is not clear.
        "echo $(cat <<END)\nb\nEND",
        "cat <<END $(ls\nb)\nEND",
        f"cat <<END\nEN{GOES_ON}D\nb\nEND",
        "cat <<END\n$(echo '\nEND\nb\n')\nEND",
        'cat <<"a\\b"\na\\b\nc\nab',
        # A word that goes on in the next line.
        f"ec{GOES_ON}ho 'a; b'",
        "echo " + "$(" * 30 + "ls 'a; b'" + ")" * 30,
        # A shell runs the text that it is given.
        "bash -c 'a; b'",
        "ls; /bin/sh -ec 'a; b'",
        "ba'sh' -c 'a; b'",
        "eval 'a; b'",
        "trap 'a; b' EXIT",
        "cat > a <<'END'\nb; c\nEND\n. ./a",
    ],
)
def test_what_is_not_clear_stays_as_it_is(command: str) -> None:
    assert without_texts(command) == command


@pytest.mark.parametrize(
    "piece",
    [
        "'",
        '"',
        "\\",
        "#",
        " #",
        "`",
        "$",
        "$(",
        "(",
        "<<",
        "<<A ",
        "<<A\n",
        "2",
        "2>&1 ",
    ]
    + [
        "a ",
        "a[",
        "case ",
        "\n",
        "' '",
        '"a" ',
        '"$(a)" ',
        "<<A\nA\n",
        f"<<A\n{GOES_ON}A\n",
    ],
)
def test_a_long_command_is_read_in_a_short_time(piece: str) -> None:
    command = piece * (8_000 // len(piece))
    begun = time.process_time()
    without_texts(command)
    without_texts("cat <<A\n" + command + "\nA")
    assert time.process_time() - begun < 1
