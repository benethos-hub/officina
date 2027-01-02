"""The hooks that Git asks before a commit refuse what has no place in the history.

Each test stages a file in a repository of its own and lets Git run a hook of this
repository there. Every secret here is made up and put together while the test runs.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from benethos_officina_common.forms_of_secrets import _FORMS, _WHOSE, secret_in

HOOKS = Path(__file__).resolve().parent.parent / ".githooks"
MIXED = "Ab1" * 14
VALUE = MIXED[:9]
DIGITS = "A1B2" * 5
BASE32 = "ABCDEFGH" * 7
AUTHOR = ("-c", "user.name=Trial", "-c", "user.email=trial@example.org")


class Yard:
    """A repository of its own that asks the hooks of this one."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.git("init", "--quiet", "--initial-branch=main", "--template=")

    def ask(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return self.of(self.folder, *arguments)

    @staticmethod
    def of(folder: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        """Run Git without the settings of the machine and of an outer Git."""
        given = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        given |= {"GIT_CONFIG_NOSYSTEM": "1"}
        given |= {"GIT_CONFIG_GLOBAL": os.environ["GIT_CONFIG_GLOBAL"]}
        given |= {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath"}
        given |= {"GIT_CONFIG_VALUE_0": HOOKS.as_posix()}
        return subprocess.run(
            ("git", *AUTHOR, *arguments),
            cwd=folder,
            env=given,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def git(self, *arguments: str) -> str:
        result = self.ask(*arguments)
        assert result.returncode == 0, result.stderr
        return result.stdout

    def write(self, name: str, text: str) -> None:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def stage(self, name: str, text: str) -> None:
        self.write(name, text)
        self.git("add", "--force", "--", name)

    def refusal(self) -> str:
        """What the hook says to the staged files. It is empty when they pass."""
        result = self.ask("hook", "run", "pre-commit")
        assert (result.returncode == 0) == (result.stderr == ""), result.stderr
        return result.stderr


def _listed(said: str) -> set[str]:
    """The lines below a heading of the hook. Each of them is one thing it refuses."""
    return {one.removeprefix("  ") for one in said.splitlines() if one[:2] == "  "}


@pytest.fixture
def yard(tmp_path: Path) -> Yard:
    return Yard(tmp_path)


# A line with a secret, and how the part that the hook refuses begins.
SECRETS = {
    f"sk-ant-{MIXED}": "sk-ant-",
    f"glpat-{MIXED}": "glpat-",
    f"glrt-{MIXED}": "glrt-",
    f"gldt-{MIXED}": "gldt-",
    f"ghp_{MIXED}": "ghp_",
    f"github_pat_{MIXED}": "github_pat_",
    f"pypi-AgE{MIXED}": "pypi-AgE",
    f"ofct_{MIXED}": "ofct_",
    f"hf_{MIXED}": "hf_",
    f"npm_{MIXED[:36]}": "npm_",
    f"dckr_pat_{MIXED}": "dckr_pat_",
    f"AKIA{DIGITS[:16]}": "AKIA",
    f"AIza{MIXED[:35]}": "AIza",
    f"AQ.{MIXED}": "AQ.",
    f"GOCSPX-{MIXED}": "GOCSPX-",
    f"ya29.{MIXED}": "ya29.",
    f"1//0{MIXED}": "1//0",
    f"abc1Q~{MIXED}": "abc1Q~",
    f"AccountKey={MIXED}==": "AccountKey=",
    f"SG.{MIXED[:22]}.{MIXED}": "SG.",
    f"xoxb-{MIXED}": "xoxb-",
    f"xapp-1-{MIXED}": "xapp-1-",
    f"sk_live_{MIXED}": "sk_live_",
    f"whsec_{MIXED}": "whsec_",
    f"SU{BASE32}": "SUABCDEFGH",
    "-----BEGIN OPENSSH " + "PRIVATE KEY-----": "BEGIN OPENSS",
    f"eyJ{MIXED}.{MIXED}.{MIXED}": "eyJ",
    f"otpauth://totp/a?secret={BASE32}": "otpauth://",
    f"Authorization: Bearer {MIXED}": "Bearer ",
    f"Authorization: Basic {MIXED}": "Basic ",
    f"authorization: token {MIXED[1:] * 2}": "token b1",
    f"Authorization: bearer {MIXED}": "bearer ",
    f"https://user:{MIXED}@git.example/one": "https://user",
    f"http://{MIXED}@git.example/one.git": "http://Ab1Ab",
    f"curl -u user:{MIXED} git.example": "curl -u user",
    f"API_KEY={MIXED}": "_KEY=",
    f"PASSWORD1={VALUE}": "PASSWORD1=",
    f"TOKEN_V2={VALUE}": "TOKEN_V2=",
    f"SECRET_ACCESS={VALUE}": "SECRET_ACCE",
    f'"client_secret": "{MIXED}"': '"client_secr',
    f"password: {VALUE}": "password: ",
    f"Passwort: {VALUE}": "Passwort: ",
    f"Kennwort={MIXED}": "Kennwort=",
    f"psql --password {VALUE}": "--password ",
    f'"db_password": "{VALUE}$x"': "password",
    # The values differ from those above, so that each line has a find of its own.
    f"GITHUB_TOKEN_FILE=ghp_{MIXED[1:]}": "ghp_b1Ab",
    f"ANTHROPIC_KEY_FILE: sk-ant-{MIXED[1:]}": "sk-ant-b1Ab",
}


def test_the_form_of_a_secret_is_refused(yard: Yard) -> None:
    """All of them are asked at once, since one run of the hook takes a while."""
    yard.stage("notes.txt", "".join(f"one line\n{line}\n" for line in SECRETS))
    said = yard.refusal()
    assert "look like a credential" in said
    told = _listed(said)
    missed = [
        begin
        for begin in SECRETS.values()
        if not any(one.startswith(begin) for one in told)
    ]
    assert missed == []
    assert max(len(one) for one in told) == 12


def test_the_first_look_finds_each_form(yard: Yard) -> None:
    """A line alone in a text gets no closer look when the first one misses it."""
    paths = ("C:|Users|ann", "|home|ann", "|mnt|d|work", "D:|work")
    lines = [*SECRETS, "ann@" + "mail.de", *(one.replace("|", "/") for one in paths)]
    yard.write("notes.txt", "".join(f"{line}\n" for line in lines))
    checks = (HOOKS / "checks.sh").as_posix()
    show = """look_closer() { printf '%s' "$suspects"; }"""
    look = f"""set -eu; . '{checks}'; {show}; check_lines "$(cat notes.txt)" lines"""
    found = yard.git("-c", f"alias.look=!{look}; :", "look").splitlines()
    assert [line for line in lines if line not in found] == []


@pytest.mark.parametrize("line", SECRETS)
def test_the_memory_knows_the_same_forms(line: str) -> None:
    assert secret_in(line) is not None


def test_the_list_above_holds_each_form_that_the_memory_knows() -> None:
    """A form for a sentence is left out. It would refuse what a document explains."""
    missing = [
        name
        for name, _, form in _FORMS
        if _WHOSE not in form and not any(re.search(form, line) for line in SECRETS)
    ]
    assert missing == []


def test_an_ordinary_text_passes(yard: Yard) -> None:
    lines = [
        "def key_of(name: str) -> IdempotencyKey:",
        "key: IdempotencyKey = made",
        "refresh_token = tokens.refresh_token",
        "OFFICINA_POSTGRES_PASSWORD_FILE=/run/secrets/postgres_password",
        "GITHUB_TOKEN_FILE=deploy/token_of_server_2",
        "anthropic_key_file: deploy/key_of_server_2",
        'idempotency_key = "send-2024-order-17"',
        "Co-Authored-By: Claude <noreply@anthropic.com>",
        "The basic idea is the first-of-its-kind.",
        "A token is stored with its hash.",
        "https://$TOKEN_OF_SERVER_2@git.example/one.git",
        "https://{user_of_the_remote_2}@git.example/one.git",
        "primary_key: user_id_2",
        "sort_key: created_at_2",
        'password="$PASSWORD_OF_USER_2"',
        "Write to a@example.org or to b@mail.example.",
        "uses: actions/checkout@v7.0.1",
        "@pytest.mark.parametrize",
        "The folder C:/Program Files/Git holds it.",
        "The remote is https://git.example/team/yard.git.",
    ]
    yard.stage("notes.txt", "\n".join(lines) + "\n")
    assert yard.refusal() == ""


def test_a_line_with_the_mark_passes(yard: Yard) -> None:
    yard.stage("notes.txt", f"ghp_{MIXED}  # pragma: allowlist secret\n")
    assert yard.refusal() == ""


def test_the_name_of_a_file_is_refused_and_ignored(yard: Yard) -> None:
    """The hook and the file ``.gitignore`` name the same files."""
    names = {
        ".env",
        ".env.local",
        ".envrc",
        ".netrc",
        ".pgpass",
        "a b.env",
        "x/secrets/y",
        "backups/monday",
        ".claude/settings.local.json",
        "data.db",
        "data.db-wal",
        "data.db.1",
        "data.sqlite3",
        "server.dump",
        "server-dump-1.sql",
        "client_secret_1.json",
        "ann.token.json",
        "deploy/id_rsa",
        "deploy/id_ed25519",
        "deploy/id_ecdsa",
        "deploy/id_dsa",
        "schlüssel.pem",
        "one.key",
        "one.p12",
        "one.pfx",
        "one.jks",
        "one.keystore",
    }
    for name in names:
        yard.write(name, "nothing\n")
    yard.write(".gitignore", (HOOKS.parent / ".gitignore").read_text(encoding="utf-8"))
    seen = yard.ask("ls-files", "-z", "--others", "--exclude-standard").stdout
    assert seen == ".gitignore\0"
    yard.git("add", "--force", ".")
    said = yard.refusal()
    assert "settings, keys or state" in said
    assert _listed(said) == names


def test_a_name_is_refused_in_any_case(yard: Yard) -> None:
    names = {
        "Secrets/one",
        "x/BACKUPS/monday",
        ".Claude/Settings.local.json",
        "Server.KEY",
        "deploy/credentials_key",
        "deploy/Postgres_Password",
    }
    for name in names:
        yard.stage(name, "nothing\n")
    assert _listed(yard.refusal()) == names


def test_an_ordinary_name_passes(yard: Yard) -> None:
    names = (".env.example", "x/server.env.example", "secrets/.gitkeep", "a.sql")
    for name in (*names, "test_api_key.py", "make_password.sh", "secrets_of_a_list"):
        yard.stage(name, "nothing\n")
    assert yard.refusal() == ""


def test_a_link_that_becomes_a_file_is_read(yard: Yard) -> None:
    """Git calls that a change of the type. The link is entered without a disk."""
    target = yard.folder / "target"
    target.write_text("elsewhere", encoding="utf-8")
    number = yard.git("hash-object", "-w", "target").strip()
    yard.git("update-index", "--add", "--cacheinfo", f"120000,{number},notes.txt")
    yard.git("commit", "--quiet", "--no-verify", "--message", "Begin")
    text = yard.folder / "text"
    text.write_text(f"ghp_{MIXED}\n", encoding="utf-8")
    number = yard.git("hash-object", "-w", "text").strip()
    yard.git("update-index", "--cacheinfo", f"100644,{number},notes.txt")
    assert yard.git("diff", "--cached", "--name-status") == "T\tnotes.txt\n"
    assert "look like a credential" in yard.refusal()


def test_an_address_of_someone_is_refused(yard: Yard) -> None:
    addresses = {"ann@" + "mail.de", "Ann.B@" + "sub.firm.com"}
    text = "".join(f"Ask {address} for it.\n" for address in addresses)
    yard.stage("notes.txt", text)
    said = yard.refusal()
    assert "not reserved for examples" in said
    assert _listed(said) == addresses


def test_a_path_of_a_machine_is_refused(yard: Yard) -> None:
    """A path is written with a bar here, since the hook reads this file as well."""
    paths = {
        "C:|Users|ann": "C:|Users|",
        "|home|ann": "|home|a",
        "|mnt|d|work": "|mnt|d|",
        "D:|work": "D:|work",
    }
    shared = "||files.example|backups".replace("|", "\\")
    text = "".join(f"{path}\n" for path in paths)
    yard.stage("notes.txt", text.replace("|", "/") + f"It lies at {shared}.\n")
    said = yard.refusal()
    assert "a path of a machine" in said
    begins = {begin.replace("|", "/") for begin in paths.values()}
    assert _listed(said) >= begins | {f"{shared}."}


@pytest.mark.parametrize(
    "unseen",
    [
        *("\x01", "\x08", "\x0b", "\x0c", "\x0e", "\x1b", "\x7f", "\x80", "\x9f"),
        *("\u00ad", "\u034f", "\u061c", "\u115f", "\u1160", "\u180b", "\u180e"),
        *("\u200b", "\u202e", "\u2060", "\u206a", "\u206f", "\u3164", "\ufe00"),
        *("\ufe0e", "\ufeff", "\uffa0", "\ufff9", "\ufffb"),
        *("\U000e0001", "\U000e0041", "\U000e007f", "\U000e0100", "\U000e01ef"),
    ],
    ids=ascii,
)
def test_a_character_nobody_sees_is_refused(yard: Yard, unseen: str) -> None:
    yard.stage("notes.txt", f"one{unseen}two\n")
    assert "a character nobody sees" in yard.refusal()


def test_what_a_person_sees_passes(yard: Yard) -> None:
    lines = [
        "one\ttwo",
        "the end of a line on Windows\r",
        "Grüße, à bientôt, 5\u00a0€ – „so“ …",
        "\u2764\ufe0f \u2705 \U0001f600",
        "漢字とかな, 中文, 한국어, ㄱㅏ, ᠮᠣᠩᠭᠣᠯ",
        "Русский, Ελληνικά, עברית, العربية, हिन्दी",
    ]
    yard.stage("notes.txt", "\n".join(lines) + "\n")
    assert yard.refusal() == ""


def test_the_bytes_of_a_photo_are_no_text(yard: Yard) -> None:
    yard.stage("one.heic", "\x01\x1b\n")
    yard.stage("two.HEIC", "\x01\x1b\n")
    assert yard.refusal() == ""


def test_a_commit_is_stopped(yard: Yard) -> None:
    yard.stage("notes.txt", "one\n")
    yard.git("commit", "--quiet", "--no-verify", "--message", "Begin")
    yard.stage("notes.txt", f"ghp_{MIXED}\n")
    assert yard.ask("commit", "--message", "Go on").returncode == 1
    assert yard.git("log", "--format=%s") == "Begin\n"


@pytest.mark.parametrize(
    ("tool", "text"),
    [
        ("grep", "exit 2"),
        ("grep", "exit 1"),
        ("sed", "exit 1"),
        ("awk", "exit 1"),
        ("tr", "exit 1"),
        ("git", 'case "$*" in *--text*) exit 3 ;; *) exec "$REAL_GIT" "$@" ;; esac'),
    ],
)
def test_a_program_that_fails_stops_the_commit(
    yard: Yard, tool: str, text: str
) -> None:
    """Nothing was read then, and the hook does not take that for a clean text."""
    yard.stage("notes.txt", "one key\n")
    assert yard.refusal() == ""
    yard.write(f"tools/{tool}", f"#!/bin/sh\n{text}\n")
    (yard.folder / "tools" / tool).chmod(0o755)
    way = 'export REAL_GIT="$(command -v git)"; PATH="$PWD/tools:$PATH"; export PATH'
    hook = (HOOKS / "pre-commit").as_posix()
    asked = yard.ask("-c", f"alias.asked=!{way}; sh '{hook}'", "asked")
    assert asked.returncode == 1


def test_a_merge_that_brings_a_secret_in_is_stopped(yard: Yard) -> None:
    yard.stage("notes.txt", "one\n")
    yard.git("commit", "--quiet", "--no-verify", "--message", "Begin")
    yard.git("switch", "--quiet", "--create", "other")
    yard.stage("other.txt", f"ghp_{MIXED}\n")
    yard.git("commit", "--quiet", "--no-verify", "--message", "Go on")
    yard.git("switch", "--quiet", "main")
    merged = yard.ask("merge", "--no-ff", "--no-edit", "other")
    assert merged.returncode != 0
    assert "look like a credential" in merged.stderr
    assert yard.git("log", "--format=%s") == "Begin\n"


def test_the_message_of_a_commit_is_read(yard: Yard) -> None:
    yard.stage("notes.txt", "one\n")
    address = "ann@" + "mail.de"
    trailer = "Co-Authored-By: Claude <noreply@anthropic.com>"
    message = f"Begin\n\n# Ask {address}.\n\n{trailer}"
    said = yard.ask("commit", "--message", message).stderr
    assert "commit-msg: lines of the message name an address" in said
    assert f"  {address}\n" in said
    yard.git("commit", "--quiet", "--message", "Begin\n\nAsk ann@example.org.")


def test_the_comments_of_an_editor_are_no_part_of_a_message(yard: Yard) -> None:
    """Git writes the author into them, and the difference below the scissors."""
    yard.write(
        "message",
        f"""Begin

# Author: Ann <{"ann@" + "mail.de"}>
# ------------------------ >8 ------------------------
+ghp_{MIXED}
""",
    )
    asked = yard.ask("hook", "run", "commit-msg", "--", "message")
    assert (asked.returncode, asked.stderr) == (0, "")


@pytest.mark.parametrize(
    "hook", [one.name for one in HOOKS.iterdir() if not one.suffix]
)
def test_a_hook_is_kept_as_a_program(hook: str) -> None:
    """Git on Linux passes a hook over that is none. Windows does not keep the bit."""
    kept = Yard.of(HOOKS.parent, "ls-files", "--stage", f".githooks/{hook}")
    if kept.returncode != 0:
        pytest.skip("the tests do not lie in a repository")
    assert kept.stdout.startswith("100755 ")


@pytest.fixture
def other_side(yard: Yard) -> Yard:
    """The yard with a remote that has its first commit."""
    yard.git("init", "--quiet", "--bare", "remote.git")
    yard.git("remote", "add", "origin", "./remote.git")
    yard.stage("notes.txt", "one\n")
    yard.git("commit", "--quiet", "--no-verify", "--message", "Begin")
    yard.git("push", "--quiet", "origin", "main")
    return yard


def test_a_push_reads_each_commit_that_goes_out(other_side: Yard) -> None:
    """The secret is gone at the tip, and the commit before would still go out."""
    address = "ann@" + "mail.de"
    other_side.stage("notes.txt", f"ghp_{MIXED}\n")
    other_side.stage("secrets/one", "nothing\n")
    message = f"Go on\n\nAsk {address}."
    other_side.git("commit", "--quiet", "--no-verify", "--message", message)
    other_side.git("rm", "--quiet", "notes.txt", "secrets/one")
    other_side.git("commit", "--quiet", "--no-verify", "--message", "Remove it")
    pushed = other_side.ask("push", "origin", "main")
    assert pushed.returncode != 0
    assert "lines of a commit look like a credential" in pushed.stderr
    assert "lines of a message name an address" in pushed.stderr
    assert {"secrets/one", address} <= _listed(pushed.stderr)
    assert other_side.git("log", "--format=%s", "origin/main") == "Begin\n"


def test_a_push_reads_no_commit_that_is_there_already(other_side: Yard) -> None:
    other_side.stage("notes.txt", f"ghp_{MIXED}\n")
    other_side.git("commit", "--quiet", "--no-verify", "--message", "Go on")
    other_side.git("push", "--quiet", "--no-verify", "origin", "main")
    other_side.git("switch", "--quiet", "--create", "other")
    other_side.stage("other.txt", "two\n")
    other_side.git("commit", "--quiet", "--no-verify", "--message", "Add another")
    other_side.git("push", "--quiet", "origin", "other")
    other_side.git("push", "--quiet", "origin", "--delete", "other")


def test_a_push_reads_what_solved_a_conflict(other_side: Yard) -> None:
    other_side.git("switch", "--quiet", "--create", "other")
    other_side.stage("notes.txt", "two\n")
    other_side.git("commit", "--quiet", "--no-verify", "--message", "Say two")
    other_side.git("switch", "--quiet", "main")
    other_side.stage("notes.txt", "three\n")
    other_side.git("commit", "--quiet", "--no-verify", "--message", "Say three")
    assert other_side.ask("merge", "other").returncode != 0
    other_side.stage("notes.txt", f"ghp_{MIXED}\n")
    other_side.git("commit", "--quiet", "--no-verify", "--message", "Merge the other")
    assert "look like a credential" in other_side.ask("push", "origin", "main").stderr


def test_a_push_reads_the_message_of_a_tag(other_side: Yard) -> None:
    """The commit behind the tag is on the other side already."""
    other_side.git("tag", "--annotate", "--message", f"One\n\nghp_{MIXED}", "one")
    # This one has a message that passes, and it leads to the other.
    other_side.git("tag", "--annotate", "--message", "Two", "two", "one")
    for name in ("one", "two"):
        pushed = other_side.ask("push", "origin", name)
        assert pushed.returncode != 0
        said = "lines of the message of a tag look like a credential"
        assert said in pushed.stderr
    assert other_side.git("ls-remote", "--tags", "origin") == ""


def test_an_ordinary_tag_is_pushed(other_side: Yard) -> None:
    other_side.git("tag", "--annotate", "--message", "Ask ann@example.org.", "one")
    other_side.git("tag", "--annotate", "--message", "", "no-message")
    other_side.git("tag", "light")
    other_side.git("push", "--quiet", "origin", "one", "no-message", "light")
    there = other_side.git("ls-remote", "--tags", "--refs", "origin")
    assert [line.rpartition("/")[2] for line in there.splitlines()] == [
        "light",
        "no-message",
        "one",
    ]
    other_side.git("push", "--quiet", "origin", "--delete", "one")
