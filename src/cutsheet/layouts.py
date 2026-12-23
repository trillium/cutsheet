"""Paper sizes and card layouts, built in or read from a user's JSON file. All lengths are inches."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


class LayoutError(Exception):
    """A paper size or layout the program cannot use."""


@dataclass(frozen=True)
class Layout:
    name: str
    paper_w: float
    paper_h: float
    cols: int
    rows: int
    card_w: float
    card_h: float
    col_gap: float
    row_gap: float
    margin_x: float
    margin_y: float


def centred(
    name: str,
    paper: tuple[float, float],
    grid: tuple[int, int],
    card: tuple[float, float],
    gap: tuple[float, float],
    margin: tuple[float, float] | None = None,
) -> Layout:
    """A grid of cards, centred on the paper unless margin gives its top-left corner."""
    (pw, ph), (cols, rows), (w, h), (gx, gy) = paper, grid, card, gap
    mx, my = margin or ((pw - cols * w - (cols - 1) * gx) / 2, (ph - rows * h - (rows - 1) * gy) / 2)
    used_w, used_h = mx + cols * w + (cols - 1) * gx, my + rows * h + (rows - 1) * gy
    if min(mx, my) < 0 or used_w > pw + 1e-9 or used_h > ph + 1e-9:
        raise LayoutError(f"layout {name}: {cols}x{rows} cards do not fit on {pw:g}x{ph:g} paper")
    return Layout(name, pw, ph, cols, rows, w, h, gx, gy, mx, my)


LETTER, TABLOID, ARCH_B, SUPER_B = (8.5, 11.0), (11.0, 17.0), (12.0, 18.0), (13.0, 19.0)
WIDE, TALL = (3.5, 2.0), (2.0, 3.5)  # business card, landscape and portrait

LAYOUTS = {
    layout.name: layout
    for layout in (
        centred("8.5x11_4r2c", LETTER, (2, 4), WIDE, (0.5, 0.125)),
        centred("8.5x11_5r2c", LETTER, (2, 5), WIDE, (0.5, 0.125)),
        centred("11x17_7r2c", TABLOID, (2, 7), WIDE, (0.25, 0.25)),
        centred("11x17_4r4c", TABLOID, (4, 4), TALL, (0.25, 0.25)),
        centred("12x18_8r3c", ARCH_B, (3, 8), WIDE, (0.25, 0.25)),
        centred("12x18_7r3c", ARCH_B, (3, 7), WIDE, (0.25, 0.25)),
        centred("13x19_5r5c", SUPER_B, (5, 5), TALL, (0.25, 0.25)),
    )
}
DEFAULT_LAYOUT = "8.5x11_5r2c"


def paper_name(size: tuple[float, float]) -> str:
    return f"{size[0]:g}x{size[1]:g}"


PAPERS = {paper_name(size): size for size in (LETTER, TABLOID, ARCH_B, SUPER_B)}


def parse_paper(text: str) -> tuple[float, float]:
    """A paper size written as WIDTHxHEIGHT in inches, such as 8.5x11."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)", text)
    if not match:
        raise LayoutError(f"paper {text!r} is not WIDTHxHEIGHT in inches, such as 8.5x11")
    width, height = float(match[1]), float(match[2])
    if min(width, height) < 2:
        raise LayoutError(f"paper {text} is smaller than 2 inches on a side")
    return width, height


def whole_sheet(paper: str) -> Layout:
    """The layout of an uncut sheet, whose read uses only the paper size."""
    width, height = parse_paper(paper)
    return Layout(paper, width, height, 0, 0, 0, 0, 0, 0, 0, 0)


def _pair(data: dict[str, object], key: str) -> tuple[float, float]:
    value = data.get(key)
    if isinstance(value, list) and len(value) == 2 and all(isinstance(v, int | float) for v in value):
        return float(value[0]), float(value[1])
    raise LayoutError(f'layout file: "{key}" must be two numbers in inches')


def _count(data: dict[str, object], key: str) -> int:
    value = data.get(key)
    # The reader needs two columns and two rows to measure both gaps.
    if isinstance(value, int) and value >= 2:
        return value
    raise LayoutError(f'layout file: "{key}" must be a whole number, 2 or more')


def load_layout(name_or_path: str) -> Layout:
    """A built-in layout by name, or a JSON file with paper, cols, rows, card, gap and optional margin."""
    if name_or_path in LAYOUTS:
        return LAYOUTS[name_or_path]
    path = Path(name_or_path)
    if not path.is_file():
        raise LayoutError(f"no layout {name_or_path!r}: give one of {', '.join(LAYOUTS)} or a JSON file")
    try:
        data = json.loads(path.read_text())
    except ValueError as err:
        raise LayoutError(f"layout file {path.name}: not valid JSON ({err})") from err
    if not isinstance(data, dict):
        raise LayoutError("layout file: the top level must be an object")
    card, gap = _pair(data, "card"), _pair(data, "gap")
    if min(card) <= 0 or min(gap) < 0:
        raise LayoutError("layout file: card sides must be positive and gaps not negative")
    return centred(
        path.stem,
        _pair(data, "paper"),
        (_count(data, "cols"), _count(data, "rows")),
        card,
        gap,
        _pair(data, "margin") if "margin" in data else None,
    )
