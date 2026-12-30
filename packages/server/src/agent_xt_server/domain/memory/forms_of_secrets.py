"""Tell a text that has the form of a password, a token or a key.

The memory outlives the run that wrote it and reaches other agents. The table names
forms alone, so a secret of another form is missed.
"""

from __future__ import annotations

import re
from typing import Final

# What the providers hand out is known by its prefix.
_FORMS: Final[tuple[tuple[str, str], ...]] = (
    ("a key of a model provider", r"\bsk-[A-Za-z0-9_-]{16,}"),
    ("a token of GitLab", r"\bglpat-[A-Za-z0-9_-]{16,}"),
    ("a token of GitHub", r"\b(gh[pousr]_[A-Za-z0-9]{16,}|github_pat_\w{20,})"),
    ("a token of PyPI", r"\bpypi-AgE[A-Za-z0-9_-]{16,}"),
    ("a key of AWS", r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    (
        "a key of Google",
        r"\bAIza[A-Za-z0-9_-]{35}|\bAQ\.[A-Za-z0-9_-]{40,}"
        r"|\bGOCSPX-[A-Za-z0-9_-]{16,}|\bya29\.[A-Za-z0-9_-]{20,}"
        r"|\b1//0[A-Za-z0-9_-]{30,}",
    ),
    ("a secret of Microsoft", r"[A-Za-z0-9_~.-]{3}[0-9]Q~[A-Za-z0-9_~.-]{30,}"),
    ("a token of Slack", r"\b(xox[aboprs]|xapp-\d)-[A-Za-z0-9-]{10,}"),
    (
        "a key of Stripe",
        r"\b[sr]k_(live|test)_[A-Za-z0-9]{16,}|\bwhsec_[A-Za-z0-9]{16,}",
    ),
    ("a seed of NATS", r"\bS[UAONC][A-Z2-7]{54,}"),
    ("a private key", r"BEGIN [A-Z ]*PRIVATE KEY"),
    ("a JSON web token", r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"),
    ("a second factor", r"\botpauth://\S*secret=[A-Z2-7]{16,}"),
    # What stands in a header, in an address or behind a name.
    (
        "a header that signs in",
        r"\b(?i:bearer|basic|token|apikey) (?=[^\s]*[0-9])[A-Za-z0-9._+/=-]{16,}",
    ),
    ("an address with a password", r"\b[a-z][a-z0-9+.-]*://[^\s/:@]*:[^\s/@]{4,}@"),
    ("a user with a password", r"\bcurl\b.*\s-u\s*[\"']?[^\s:]+:[^\s\"']{4,}"),
    # The value has a digit and a letter, which a word seldom has both of. One that
    # begins with a slash is a path, and one with a bracket is code.
    (
        "a password or a key",
        r"(?i:token|secret|password|passwd|passphrase|pwd|api[_-]?key|_key|_pass)"
        r"[\"'`]?\s*(?:[:=]|\bis\b)\s*[\"'`]?"
        r"(?=[^\s\"'`]*[0-9])(?=[^\s\"'`]*[A-Za-z])"
        r"[^\s\"'`/$<({\[][^\s\"'`<>(){}\[\]]{7,}+(?![(\[{<])",
    ),
)
_COMPILED = tuple((name, re.compile(form)) for name, form in _FORMS)


def secret_in(text: str) -> str | None:
    """Return what a text seems to hold, or ``None``. It never returns the secret."""
    return next((name for name, form in _COMPILED if form.search(text)), None)
