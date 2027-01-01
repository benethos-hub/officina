"""Make the images of ``brand/`` from their sources.

    python assets/build.py
        writes brand/icon.png, 512 by 512, from brand/icon.svg, and
        brand/social-preview.png, 1280 by 640, from social.py and the icon
    python assets/build.py --check
        names what is missing or not made from its source, and writes nothing

The images are rendered with a headless Chromium browser: Chrome, Edge or
Chromium. Run the script again whenever ``icon.svg`` or ``social.py``
changes, and commit the PNG files with it.

Each PNG file carries the hash of the SVG it was made from. So ``--check``
needs no browser.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import social

ASSETS = Path(__file__).resolve().parent
ICON_SOURCE = ASSETS / "brand/icon.svg"
ICON = ASSETS / "brand/icon.png"
ICON_SIZE = 512
SOCIAL = ASSETS / "brand/social-preview.png"

_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# The signature, then the header chunk: length, name, 13 bytes, checksum.
_HEADER_END = len(_SIGNATURE) + 4 + 4 + 13 + 4
_MARK = b"Source\0"
_ROOT_SIZE = re.compile(r'^(<svg [^>]*?)width="([\d.]+)" height="([\d.]+)"')


def placed(svg: str, size: int) -> str:
    """The icon in the middle of a square of ``size``, as high as it."""
    found = _ROOT_SIZE.match(svg)
    if not found:
        raise ValueError("the icon names no width and height")
    width = size * float(found[2]) / float(found[3])
    inner = (
        f'{found[1]}x="{(size - width) / 2:g}" y="0" width="{width:g}" '
        f'height="{size}"' + svg[found.end() :]
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" '
        f'height="{size}" viewBox="0 0 {size} {size}">\n{inner}</svg>\n'
    )


def _browsers() -> list[str]:
    """Where a Chromium browser may be, by name and by its usual place."""
    names = ["chromium", "chromium-browser", "google-chrome", "chrome", "msedge"]
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        programs = os.environ.get(variable)
        if programs:
            names.append(rf"{programs}\Google\Chrome\Application\chrome.exe")
            names.append(rf"{programs}\Microsoft\Edge\Application\msedge.exe")
    names.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    return names


def _browser() -> str:
    for name in _browsers():
        found = shutil.which(name) or (name if Path(name).is_file() else None)
        if found:
            return found
    raise RuntimeError("no Chromium browser found: Chrome, Edge or Chromium")


def _screenshot(page: str, width: int, height: int) -> bytes:
    """A page given as SVG text as a PNG file, on no background."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        source = Path(folder) / "page.svg"
        source.write_text(page, "utf-8")
        shot = Path(folder) / "screenshot.png"
        subprocess.run(
            [
                _browser(),
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--default-background-color=00000000",
                "--force-device-scale-factor=1",
                f"--user-data-dir={Path(folder) / 'profile'}",
                f"--window-size={width},{height}",
                f"--screenshot={shot}",
                source.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
        if not shot.is_file() or shot.stat().st_size == 0:
            raise RuntimeError("the browser wrote no screenshot")
        return shot.read_bytes()


def _chunks(png: bytes) -> list[bytes]:
    """The chunks of a PNG file behind its header, each as it is stored."""
    if not png.startswith(_SIGNATURE) or png[12:16] != b"IHDR":
        raise ValueError("not a PNG file")
    rest, position = png[_HEADER_END:], 0
    found: list[bytes] = []
    while position < len(rest):
        if position + 12 > len(rest):
            raise ValueError("a chunk of the PNG file is cut short")
        (length,) = struct.unpack(">I", rest[position : position + 4])
        end = position + 12 + length
        if end > len(rest):
            raise ValueError("a chunk of the PNG file is cut short")
        found.append(rest[position:end])
        position = end
    if not found or found[-1][4:8] != b"IEND":
        raise ValueError("the PNG file does not end with its last chunk")
    return found


def _is_stamp(chunk: bytes) -> bool:
    return chunk[4:8] == b"tEXt" and chunk[8:].startswith(_MARK)


def _stamp(name: str, text: str) -> bytes:
    """The text chunk that names the hash of the source ``name``."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    data = _MARK + f"{name} sha256:{digest}".encode("ascii")
    return (
        struct.pack(">I", len(data))
        + b"tEXt"
        + data
        + struct.pack(">I", zlib.crc32(b"tEXt" + data))
    )


def stamped(png: bytes, name: str, text: str) -> bytes:
    """``png`` with the hash of its source behind its header.

    A stamp from before is replaced. So a change of the source that leaves
    the pixels as they were still changes the PNG file.
    """
    kept = [chunk for chunk in _chunks(png) if not _is_stamp(chunk)]
    return png[:_HEADER_END] + _stamp(name, text) + b"".join(kept)


def _wrong(image: Path, size: tuple[int, int], source: str, text: str) -> list[str]:
    """What is wrong with an image that is made from ``text`` of ``source``."""
    if not image.is_file():
        return [f"{image.name} is missing"]
    png = image.read_bytes()
    try:
        chunks = _chunks(png)
    except ValueError as error:
        return [f"{image.name}: {error}"]
    found: list[str] = []
    width, height = struct.unpack(">II", png[16:24])
    if (width, height) != size:
        wanted = f"{size[0]} by {size[1]}"
        found.append(f"{image.name} is {width} by {height}, not {wanted}")
    if _stamp(source, text) not in chunks:
        found.append(f"{image.name} was not made from this {source}")
    return found


def problems() -> list[str]:
    """What is wrong with the images as they lie in ``brand/``."""
    if not ICON_SOURCE.is_file():
        return [f"{ICON_SOURCE.name} is missing"]
    svg = ICON_SOURCE.read_text("utf-8")
    square = (ICON_SIZE, ICON_SIZE)
    return _wrong(ICON, square, ICON_SOURCE.name, svg) + _wrong(
        SOCIAL, social.SIZE, "social.py", social.page(svg)
    )


def render_icon() -> None:
    svg = ICON_SOURCE.read_text("utf-8")
    png = _screenshot(placed(svg, ICON_SIZE), ICON_SIZE, ICON_SIZE)
    ICON.write_bytes(stamped(png, ICON_SOURCE.name, svg))


def render_social() -> None:
    page = social.page(ICON_SOURCE.read_text("utf-8"))
    png = _screenshot(page, *social.SIZE)
    SOCIAL.write_bytes(stamped(png, "social.py", page))


def main(arguments: list[str]) -> int:
    if arguments not in ([], ["--check"]):
        print("usage: build.py [--check]", file=sys.stderr)
        return 2
    if not arguments:
        render_icon()
        render_social()
    found = problems()
    for problem in found:
        print(problem, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
