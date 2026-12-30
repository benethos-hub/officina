"""Replace one passage of a text."""

from __future__ import annotations

from benethos_officina_worker.tools.files import FileRefusedError


def replace_passage(content: bytes, name: str, passage: str, new: str) -> str:
    """Return the text of a file with another text in the place of a passage.

    The passage has to stand there exactly once. Raise ``FileRefusedError``.
    """
    if not passage:
        raise FileRefusedError("The passage is empty.")
    try:
        # Every end of a line stays as it is.
        text = content.decode()
    except UnicodeDecodeError:
        raise FileRefusedError(f"{name} is no text in UTF-8.") from None
    if "\r\n" in text:
        # The tool that reads a file does not show this end of a line.
        passage, new = _with_crlf(passage), _with_crlf(new)
    # Places that overlap count too.
    first = text.find(passage)
    if first < 0:
        raise FileRefusedError(f"The passage does not stand in {name}.")
    if text.find(passage, first + 1) >= 0:
        raise FileRefusedError(
            f"The passage stands in {name} more than once. Give more of the text"
            " around it."
        )
    return text[:first] + new + text[first + len(passage) :]


def encoded(text: str) -> bytes:
    """Return a text as it lies in a file, or raise ``FileRefusedError``."""
    try:
        return text.encode()
    except UnicodeEncodeError:
        raise FileRefusedError("The text holds a character that is not valid.") from (
            None
        )


def _with_crlf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", "\r\n")
