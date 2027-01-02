"""Read a command as the shell reads it, so that a rule takes no text for a command.

A text is what stands in quotes, behind a backslash, in a comment or in the body of a
here-document. This module reads the usual forms of a command alone. Where a shell could
read one in another way, it does not guess.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Final, NamedTuple

# What the rules take for the beginning of another command, and the space between words.
_IN_A_TEXT: Final = str.maketrans(dict.fromkeys(";&|(`{\n \t", "_"))
# A shell runs the text that another command hands it. So there no text is only a text.
_TO_A_SHELL: Final = re.compile(
    r"""(?:\A|[\s;&|()/"'\\])(?:(?:r?ba|da|z|k)?sh|eval|source|trap)(?:\Z|[\s;&|()<>"'])"""
    r"|(?:\A|[;&|({\n])[ \t]*\.[ \t]"
)
# The errors of a command go where its output goes, or nowhere. That starts nothing.
_ERRORS: Final = re.compile(r"2>(?:&1|[ \t]*/dev/null)(?=[ \t;|&)\n]|\Z)")
# A here-document with a word of a plain form. With quotes its body is only a text.
_HEREDOC: Final = re.compile(
    r"<<(?P<tabs>-?)[ \t]*(?P<quote>['\"]?)(?P<word>[\w.-]+)(?P=quote)"
    r"(?=[\s;&|<>)]|\Z)"
)
# The value of a variable without anything that is done to it.
_VARIABLE: Final = re.compile(r"\$\{\w+\}")
_PLAIN: Final = re.compile(r"[^\\'\"$`()<#2\n]+")
# In a sum `<<` begins no here-document and `#` no comment.
_SUM: Final = re.compile(r"(?<=[\w$])\[")
_CASE: Final = re.compile(r"\bcase\b")
_BETWEEN_WORDS: Final = frozenset(" \t\n;&|()")
# So many commands may stand one inside the other. More of them are not read.
_MOST_DEEP: Final = 20


class _UnreadError(Exception):
    """The command is written in a way that this module does not read."""


class _Heredoc(NamedTuple):
    """A here-document whose body begins with the next line."""

    # The line that ends it, and whether tabs in front of that one do not count.
    word: str
    tabs: bool
    # Whether the shell runs nothing that stands in its body.
    is_literal: bool


def without_texts(command: str) -> str:
    """Return a command whose texts hold no operator of the shell any more.

    What the shell runs inside of a text stays as it is. A command that cannot be read
    is returned unchanged, and so is one that hands a text to a shell.
    """
    reader = _Reader(command)
    try:
        reader.code(None)
    except _UnreadError:
        return command
    read = "".join(reader.found)
    return command if _TO_A_SHELL.search(read) else read


class _Reader:
    """Goes through a command once, from its beginning to its end."""

    def __init__(self, command: str) -> None:
        self.found: list[str] = []
        self._text = command
        self._at = 0
        self._level = 0
        # Whether a word begins here. A comment can only begin there.
        self._between = True
        self._may_be_sum = False
        self._waiting: list[_Heredoc] = []
        self._steps: Mapping[str, Callable[[], None]] = {
            "#": self._comment,
            "2": self._errors,
            "\\": self._escaped,
            "'": self._single,
            '"': self._double,
            "`": self._unread,
            "$": self._dollar,
            "<": self._input,
            "\n": self._line_end,
        }

    def code(self, closes: str | None) -> None:
        """Read commands up to what closes them, or to the end."""
        self._level += 1
        # Where the body of a here-document stands is not clear then.
        if self._level > _MOST_DEEP or self._waiting:
            raise _UnreadError
        deep = 0
        while self._at < len(self._text):
            sign = self._text[self._at]
            if sign == closes and not deep:
                break
            if step := self._steps.get(sign):
                step()
            elif plain := _PLAIN.match(self._text, self._at):
                self._plain(plain)
            else:
                deep += 1 if sign == "(" else -1
                self._bracket()
        if self._waiting or (closes and self._at == len(self._text)):
            raise _UnreadError
        self._level -= 1

    def _unread(self) -> None:
        raise _UnreadError

    def _take(self, length: int, *, as_text: bool = False) -> None:
        piece = self._text[self._at : self._at + length]
        self.found.append(piece.translate(_IN_A_TEXT) if as_text else piece)
        self._between = not as_text and piece[-1:] in _BETWEEN_WORDS
        self._at += length

    def _plain(self, plain: re.Match[str]) -> None:
        if self._level > 1 and _CASE.search(plain[0]):
            # A bracket of its patterns closes nothing.
            raise _UnreadError
        self._may_be_sum |= bool(_SUM.search(self._text, self._at, plain.end()))
        self._take(len(plain[0]))

    def _bracket(self) -> None:
        if self._text.startswith("=(", self._at - 1):
            # A list of values. The shell reads quotes and lines in another way there.
            raise _UnreadError
        self._may_be_sum |= self._text.startswith("((", self._at)
        self._take(1)

    def _comment(self) -> None:
        if not self._between:
            self._take(1)
        elif self._may_be_sum:
            raise _UnreadError
        else:
            end = self._text.find("\n", self._at)
            self._take((end if end >= 0 else len(self._text)) - self._at, as_text=True)

    def _errors(self) -> None:
        found = _ERRORS.match(self._text, self._at) if self._between else None
        if found:
            self._at = found.end()
        else:
            self._take(1)

    def _escaped(self) -> None:
        if not self._text.startswith("\\\n", self._at):
            self._take(2, as_text=True)
        elif self._between:
            # The command goes on in the next line. The rules look at that one too.
            self._take(2)
        else:
            # A word goes on in the next line.
            raise _UnreadError

    def _single(self) -> None:
        end = self._text.find("'", self._at + 1)
        if end < 0:
            raise _UnreadError
        self._take(end + 1 - self._at, as_text=True)

    def _double(self) -> None:
        self._take(1)
        while self._at < len(self._text):
            if self._text[self._at] == '"':
                self._take(1)
                return
            self._in_double()
        raise _UnreadError

    def _in_double(self) -> None:
        """Read on in a text in which the shell still runs what stands in it."""
        sign = self._text[self._at]
        if sign in "\\$`":
            self._steps[sign]()
        else:
            self._take(1, as_text=True)

    def _dollar(self) -> None:
        if self._text.startswith("$(", self._at):
            self._take(2)
            # Two brackets begin a sum.
            self._may_be_sum |= self._text.startswith("(", self._at)
            self.code(")")
            self._take(1)
            self._between = False
        elif variable := _VARIABLE.match(self._text, self._at):
            self._take(len(variable[0]), as_text=True)
        elif self._text.startswith(("${", "$'"), self._at):
            raise _UnreadError
        else:
            self._take(1)

    def _input(self) -> None:
        if self._text.startswith("<<<", self._at):
            self._take(3)
        elif self._text.startswith("<<", self._at):
            found = _HEREDOC.match(self._text, self._at)
            if found is None:
                raise _UnreadError
            self._waiting.append(
                _Heredoc(found["word"], bool(found["tabs"]), bool(found["quote"]))
            )
            self._take(len(found[0]))
        else:
            self._take(1)

    def _line_end(self) -> None:
        waiting, self._waiting = self._waiting, []
        self._take(1)
        if waiting and self._may_be_sum:
            raise _UnreadError
        if waiting:
            # What follows is the body of a here-document and no command.
            self.found[-1] = " "
        for one in waiting:
            self._body(one)

    def _body(self, heredoc: _Heredoc) -> None:
        while self._at < len(self._text):
            end = self._text.find("\n", self._at)
            end = len(self._text) if end < 0 else end
            line = self._text[self._at : end]
            if (line.lstrip("\t") if heredoc.tabs else line) == heredoc.word:
                self._take(end - self._at, as_text=True)
                return
            if heredoc.is_literal:
                self._take(end + 1 - self._at, as_text=True)
                continue
            while self._at < min(end + 1, len(self._text)):
                self._in_double()
            if self._at > end + 1:
                # The shell looks for the end line by line, also inside of a command.
                raise _UnreadError
        raise _UnreadError
