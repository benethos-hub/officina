"""Tell a text that has the form of a password, a token or a key, or strike these.

The memory outlives the run that wrote it and reaches other agents. A person takes the
histories of a project along. The table names forms alone, so a secret of another form
is missed.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Final

# What stands behind a name. It has a digit and a letter, which a word seldom has both
# of. One that begins with a slash is a path, and one with a bracket is code. An
# address is told by the forms for it alone.
_VALUE: Final = (
    r"(?!(?i:https?)://)(?=[^\s\"'`]*[0-9])(?=[^\s\"'`]*[A-Za-z])"
    r"(?P<value>[^\s\"'`/$<({\[][^\s\"'`<>(){}\[\]]{7,}+)(?![(\[{<])"
)
_PASSWORD: Final = (
    r"token|secret|password|passwd|passphrase|passwort|kennwort|pwd|api[_-]?key"
)
# A key that names a row, a place in a cache or an order opens nothing.
_KEY: Final = r"(?<!primary)(?<!foreign)(?<!cache)(?<!sort)(?<!idempotency)_key"
# The name of a setting that goes on behind the word, such as with a number. The name of
# a file is none.
_SETTING: Final = (
    r"(?:TOKEN|SECRET|PASSWORD|PASSWD|PWD|_KEY|_PASS)[A-Z0-9_]{0,40}(?<!_FILE)"
    r"\s{0,3}=\s{0,3}[\"'`]?"
)
# What says that a value follows. In Markdown it can stand between stars or in a table.
_FOLLOWS: Final = r"[\"'`*]{0,3}\s*(?:[:=|]|\b(?:is|ist|lautet)\b)[\s\"'`*]*"
# A sentence can say whose password it is. The number of these words is limited, so that
# a long text costs little time.
_WHOSE: Final = r"(?:\s{1,3}[^\s|]{0,40}[^\s|.,;:!?]){1,8}?"

# A private key goes from its first line to its last one. A text can be cut before that
# one. Then all belongs to the key that a key can hold, when it looks like one.
_OF_A_KEY: Final = r"[A-Z ]*PRIVATE KEY(?: BLOCK)?(?: ?-{2,5})?"
_WHOLE_KEY: Final = (
    rf"(?:-{{2,5}} ?)?BEGIN {_OF_A_KEY}(?:(?s:.{{0,20000}}?)END {_OF_A_KEY}"
    r"|(?=(?s:.{0,200}?)[A-Za-z0-9+/=]{40})[\sA-Za-z0-9+/=\\:,|>-]*)?"
)

# One of these stands in every name of a password.
_WORDS = ("token", "secret", "pass", "kennwort", "pwd", "_key", "api-key", "apikey")

# What a form is of, its signs, and the form. A text of the form holds one of the signs,
# in small or in large letters. To look for them first saves most of the time. A form
# without a sign is always tried. What the providers hand out is known by its prefix.
_FORMS: Final[tuple[tuple[str, tuple[str, ...], str], ...]] = (
    ("a key of a model provider", ("sk-",), r"\bsk-[A-Za-z0-9_-]{16,}"),
    (
        "a token of GitLab",
        ("glpat-", "glrt-", "gldt-", "glptt-", "glcbt-"),
        r"\bgl(?:pat|rt|dt|ptt|cbt)-[A-Za-z0-9_-]{16,}",
    ),
    (
        "a token of GitHub",
        ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_"),
        r"\b(gh[pousr]_[A-Za-z0-9]{16,}|github_pat_\w{20,})",
    ),
    ("a token of PyPI", ("pypi-age",), r"\bpypi-AgE[A-Za-z0-9_-]{16,}"),
    (
        "a token of a registry",
        ("hf_", "npm_", "dckr_pat_"),
        r"\b(?:hf_|npm_|dckr_pat_)[A-Za-z0-9_-]{20,}",
    ),
    ("a token of Officina", ("ofct_",), r"\bofct_[A-Za-z0-9_-]{16,}"),
    ("a key of AWS", ("akia", "asia"), r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    (
        "a key of Google",
        ("aiza", "aq.", "gocspx-", "ya29.", "1//0"),
        r"\bAIza[A-Za-z0-9_-]{35}|\bAQ\.[A-Za-z0-9_-]{40,}"
        r"|\bGOCSPX-[A-Za-z0-9_-]{16,}|\bya29\.[A-Za-z0-9_-]{20,}"
        r"|\b1//0[A-Za-z0-9_-]{30,}",
    ),
    (
        "a secret of Microsoft",
        ("q~", "accountkey="),
        r"[A-Za-z0-9_~.-]{3}[0-9]Q~[A-Za-z0-9_~.-]{30,}"
        r"|\bAccountKey=[A-Za-z0-9+/=]{40,}",
    ),
    (
        "a key of SendGrid",
        ("sg.",),
        r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}",
    ),
    (
        "a token of Slack",
        ("xox", "xapp-"),
        r"\b(xox[aboprs]|xapp-\d)-[A-Za-z0-9-]{10,}",
    ),
    (
        "a key of Stripe",
        ("k_live_", "k_test_", "whsec_"),
        r"\b[sr]k_(live|test)_[A-Za-z0-9]{16,}|\bwhsec_[A-Za-z0-9]{16,}",
    ),
    ("a seed of NATS", (), r"\bS[UAONC][A-Z2-7]{54,}"),
    ("a private key", ("private key",), _WHOLE_KEY),
    ("a JSON web token", ("eyj",), r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"),
    ("a second factor", ("otpauth://",), r"\botpauth://\S*secret=[A-Z2-7]{16,}"),
    # What stands in a header, in an address or behind a name.
    (
        "a header that signs in",
        ("bearer ", "basic ", "token ", "apikey "),
        r"\b(?i:bearer|basic|token|apikey) (?=[^\s]*[0-9])[A-Za-z0-9._+/=-]{16,}",
    ),
    (
        "an address with a password",
        ("://",),
        r"\b[a-z][a-z0-9+.-]{0,30}://[^\s/:@]*:[^\s/@]{4,}@",
    ),
    (
        "an address with a token",
        ("://",),
        r"\b[a-z][a-z0-9+.-]{0,30}://"
        r"(?=[^\s/:@]*[0-9])(?=[^\s/:@]*[A-Za-z])[^\s/:@]{16,}@",
    ),
    (
        "a user with a password",
        ("curl",),
        r"\bcurl\b.*\s-u\s*[\"']?[^\s:]+:[^\s\"']{4,}",
    ),
    (
        "a password or a key",
        _WORDS,
        rf"(?i:(?:{_PASSWORD}|{_KEY}|_pass){_FOLLOWS}){_VALUE}",
    ),
    ("a password or a key", _WORDS, _SETTING + _VALUE),
    (
        "a password or a key",
        _WORDS,
        rf"\b(?i:(?:{_PASSWORD})\b{_WHOSE}{_FOLLOWS}){_VALUE}",
    ),
    (
        "a password or a key",
        _WORDS,
        rf"(?i:--[\w-]{{0,30}}(?:{_PASSWORD})\s+)[\"'`]?{_VALUE}",
    ),
)
_COMPILED = tuple((name, signs, re.compile(form)) for name, signs, form in _FORMS)

# What stands in the place of a secret begins with this. The form follows.
STRUCK: Final = "[struck: "
# Inside of JSON a quote and the end of a line are written with backslashes, more of
# them the deeper the text lies. No form knows them so. For the look they give way to a
# quote and to spaces, as many as keep every place.
_ESCAPED: Final = re.compile(r"\\+([\"nrt])")


def secret_in(text: str) -> str | None:
    """Return what a text seems to hold, or ``None``. It never returns the secret."""
    return next((name for name, form in _forms_for(text) if form.search(text)), None)


def strike_secrets(text: str) -> str:
    """Return a text with a mark in the place of all that has the form of a secret.

    The words that tell of a password stay. Only what follows them is struck.
    """
    found = _places(text)
    if "\\" in text:
        # Of two that begin at one place this one counts. It ends where its line ends.
        found |= _places(_ESCAPED.sub(_as_plain, text))
    parts, end = [], 0
    for start, (stop, name) in sorted(found.items()):
        if start >= end:
            parts += [text[end:start], f"{STRUCK}{name}]"]
        end = max(end, stop)
    return "".join([*parts, text[end:]])


def _places(text: str) -> dict[int, tuple[int, str]]:
    """Say where the secrets begin, and of each where it ends and what it is."""
    found: dict[int, tuple[int, str]] = {}
    for name, form in _forms_for(text):
        for one in form.finditer(text):
            start, stop = one.span("value" if "value" in form.groupindex else 0)
            if start not in found or stop > found[start][0]:
                found[start] = stop, name
    return found


def _forms_for(text: str) -> Iterator[tuple[str, re.Pattern[str]]]:
    folded = text.casefold()
    for name, signs, form in _COMPILED:
        if not signs or any(sign in folded for sign in signs):
            yield name, form


def _as_plain(escaped: re.Match[str]) -> str:
    return ('"' if escaped[1] == '"' else "").ljust(len(escaped[0]))
