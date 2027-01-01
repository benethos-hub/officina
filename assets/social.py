"""The social preview of the repository as an SVG page.

A social preview is the image that GitHub shows when somebody shares a link to
the repository. It is built from the colours and the cells of ``brand/icon.svg``:
the icon, the name, one line and the status at the left, and at the right the
cells of the icon, large, inside a comb of outlined cells.

The texts use a font of the machine that renders them.
"""

from __future__ import annotations

import math
import re

SIZE = (1280, 640)

# The words.
NAME = "Officina"
LINE = "AI agents that work together on projects and tasks"
# The status of the project, in one word. It is the only word on the image that
# ages. An empty one leaves the label out.
STATUS = "pre-alpha"

# The colours. The ground goes from a light spot at the right to a dark edge.
_GROUND = ("#155A74", "#0B3244", "#061A24")
_NAME_COLOUR = "#FFFFFF"
_ACCENT = "#A5E4F1"  # the line, the label and the prompt
_COMB = "#67C3D6"  # the outlined cells

# The large cells: the middle of the one with the prompt, and the radius of one.
_CENTRE = (1068.0, 320.0)
_RADIUS = 66.0

_FONT = (
    "'Segoe UI Variable Display', 'Segoe UI', Inter, 'Helvetica Neue', Arial,"
    " sans-serif"
)
_ROOT_SIZE = re.compile(r'^(<svg [^>]*?)width="([\d.]+)" height="([\d.]+)"')
# The centres of the six agents in the icon, and whether each one is at work.
_CELLS = (
    (158, 100, True),
    (129, 150, False),
    (71, 150, True),
    (42, 100, False),
    (71, 50, True),
    (129, 50, False),
)
# The radius of a cell in the icon.
_CELL = 27


def _cell(x: float, y: float, radius: float, paint: str) -> str:
    """A cell that stands on one corner, as in the icon."""
    half = radius * math.sqrt(3) / 2
    corners = (
        (x, y - radius),
        (x + half, y - radius / 2),
        (x + half, y + radius / 2),
        (x, y + radius),
        (x - half, y + radius / 2),
        (x - half, y - radius / 2),
    )
    path = "M" + " L".join(f"{cx:.1f} {cy:.1f}" for cx, cy in corners) + " Z"
    return f'<path d="{path}" stroke-linejoin="round" {paint}/>'


def _pitch(radius: float) -> float:
    """From one cell of the comb to the next, with the gap of the icon."""
    return 58 * radius / _CELL


def _agents(x: float, y: float, radius: float) -> str:
    """The console and its six agents, laid out as in the icon."""
    unit = radius / _CELL
    cells = "".join(
        _cell(
            x + (cx - 100) * unit,
            y + (cy - 100) * unit,
            radius,
            f'fill="url(#s-paper)" stroke="#E0F4F8"'
            f' stroke-width="{radius * 0.22:.1f}" opacity="{1 if at_work else 0.45}"',
        )
        for cx, cy, at_work in _CELLS
    )
    screen = f'fill="url(#s-screen)" stroke="#0F3A4A" stroke-width="{6 * unit:.1f}"'
    prompt = (
        f'<g transform="translate({x - 100 * unit:.1f} {y - 100 * unit:.1f})'
        f' scale({unit:.3f})" fill="none" stroke="{_ACCENT}" stroke-width="5"'
        ' stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M87 91 L97 100 L87 109"/><path d="M102 109 H115"/></g>'
    )
    return cells + _cell(x, y, radius, screen) + prompt


def _comb(centre: tuple[float, float], radius: float) -> str:
    """Outlined cells on the same comb as the agents, fading to the left."""
    step = _pitch(radius)
    found = []
    for row in range(-4, 5):
        for column in range(-7, 4):
            x = centre[0] + (column + (row % 2) / 2) * step
            y = centre[1] + row * step * math.sqrt(3) / 2
            away = math.hypot(x - centre[0], y - centre[1])
            if away < step * 1.1 or x < 520:
                continue
            seen = min(1.0, (x - 520) / 420) * max(0.25, 1 - away / 900)
            fill = (
                f'fill="{_COMB}" fill-opacity="{0.13 * seen:.3f}"'
                if (row * 5 + column * 3) % 7 == 0
                else 'fill="none"'
            )
            line = f'stroke="{_COMB}" stroke-width="2.5"'
            paint = f'{fill} {line} stroke-opacity="{0.4 * seen:.3f}"'
            found.append(_cell(x, y, radius, paint))
    return "".join(found)


def _text(
    x: float,
    y: float,
    words: str,
    size: int,
    fill: str,
    *,
    weight: int = 400,
    anchor: str = "start",
    spacing: float = 0,
) -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="{_FONT}" font-size="{size}"'
        f' font-weight="{weight}" letter-spacing="{spacing}"'
        f' text-anchor="{anchor}" fill="{fill}">{words}</text>'
    )


def _label(x: float, y: float) -> str:
    """The status in a small pill, its left edge at ``x``, its middle at ``y``."""
    if not STATUS:
        return ""
    width = 11 * len(STATUS) + 34
    return (
        f'<rect x="{x}" y="{y - 18}" width="{width}" height="36" rx="18"'
        f' fill="{_ACCENT}" fill-opacity=".1" stroke="{_ACCENT}"'
        ' stroke-opacity=".55" stroke-width="1.5"/>'
        + _text(x + width / 2, y + 7, STATUS, 20, _ACCENT, weight=600, anchor="middle")
    )


def _icon(svg: str, x: float, y: float, height: float) -> str:
    """The icon with its left upper corner at ``x`` and ``y``."""
    found = _ROOT_SIZE.match(svg)
    if not found:
        raise ValueError("the icon names no width and height")
    width = height * float(found[2]) / float(found[3])
    return (
        f'{found[1]}x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}"'
        + svg[found.end() :]
    )


def _defs() -> str:
    """The paints of the cells, as in the icon, and of the ground."""
    light, middle, dark = _GROUND
    return (
        '<linearGradient id="s-paper" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#FFFFFF"/>'
        '<stop offset="1" stop-color="#E0F4F8"/></linearGradient>'
        '<linearGradient id="s-screen" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#0F3A4A"/>'
        '<stop offset="1" stop-color="#0A2733"/></linearGradient>'
        '<radialGradient id="s-ground" cx=".82" cy=".45" r=".9">'
        f'<stop offset="0" stop-color="{light}"/>'
        f'<stop offset=".5" stop-color="{middle}"/>'
        f'<stop offset="1" stop-color="{dark}"/></radialGradient>'
    )


def page(icon: str) -> str:
    """The social preview with ``icon``, the text of ``brand/icon.svg``."""
    width, height = SIZE
    body = (
        f'<rect width="{width}" height="{height}" fill="url(#s-ground)"/>'
        + _comb(_CENTRE, _RADIUS)
        + _agents(*_CENTRE, _RADIUS)
        + _icon(icon, 74, 84, 152)
        + _text(80, 408, NAME, 152, _NAME_COLOUR, weight=700, spacing=-3)
        + _text(86, 488, LINE, 34, _ACCENT)
        + _label(86, 548)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}"'
        f' height="{height}" viewBox="0 0 {width} {height}">'
        f"<defs>{_defs()}</defs>{body}</svg>\n"
    )
