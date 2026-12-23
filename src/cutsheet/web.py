"""The web page's way into the reader: photos in as bytes, plain words and overlay pictures out.

The page runs this in the browser under Pyodide, so it imports nothing the reader does not.
"""

from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from cutsheet.duplex import Duplex
from cutsheet.fit import LayoutFit, MixedSheetsError
from cutsheet.layouts import LAYOUTS, PAPERS, Layout, LayoutError, load_layout, whole_sheet
from cutsheet.reading import ReadError, Reading, Request, read

Fact = tuple[str, str]

# A command-line flag named in a reader message, always in brackets so the page can leave it out.
FLAG_NOTE = re.compile(r" \([^()]*--[^()]*\)")
FLIP_NAMES = {"top-bottom": "Top to bottom", "left-right": "Left to right"}
FLIP_SOURCE = {"option": "as you chose", "assumed": "assumed, not read"}


@dataclass(frozen=True)
class PageReading:
    summary: str  # JSON: text and bytes are what cross from Python to the page without conversion
    overlays: dict[str, bytes]


def piece_choices() -> dict[str, dict[str, str]]:
    """What a photo may show, grouped for the page's list: the value read_upload takes, and its label."""
    return {
        "Whole sheet, not cut": {
            f"sheet {name}": f"Whole {width:g} x {height:g} in sheet"
            for name, (width, height) in PAPERS.items()
        },
        "Cut cards": {
            f"cards {layout.name}": f"{layout.cols * layout.rows} cards from {layout.paper_w:g} x "
            f"{layout.paper_h:g} in ({layout.cols} across, {layout.rows} down)"
            for layout in LAYOUTS.values()
        },
    }


def plain(message: str) -> str:
    text = FLAG_NOTE.sub("", message)
    return text[0].upper() + text[1:] + ("" if text.endswith((".", "?")) else ".")


def moved(value: float, ahead: str, behind: str) -> str:
    return f"{abs(value):.3f} in {ahead if value > 0 else behind}"


def turned(degrees: float) -> str:
    return f"{abs(degrees):.2f}° {'clockwise' if degrees > 0 else 'counterclockwise'}"


def cut_facts(fit: LayoutFit, layout: Layout) -> list[Fact]:
    return [
        (
            "First card's corner",
            f"{fit.margin_x:.3f} in from the left, {fit.margin_y:.3f} in from the top "
            f"(planned {layout.margin_x:.3f} and {layout.margin_y:.3f})",
        ),
        (
            "Gap between cards",
            f"{fit.col_gap:.3f} in across, {fit.row_gap:.3f} in down "
            f"(planned {layout.col_gap:.3f} and {layout.row_gap:.3f})",
        ),
        ("Turn of the cut", turned(fit.turn_deg)),
    ]


def back_facts(duplex: Duplex) -> list[Fact]:
    steps = []
    if round(duplex.turn_deg, 2):
        steps.append(f"turn it {turned(duplex.turn_deg)} about its center")
    moves = [
        moved(value, ahead, behind)
        for value, ahead, behind in ((duplex.shift_x, "right", "left"), (duplex.shift_y, "down", "up"))
        if round(value, 3)
    ]
    if moves:
        steps.append(f"move it {' and '.join(moves)}")
    source = FLIP_SOURCE.get(duplex.flip_decided_by, "read from the photos")
    return [
        ("To line up the back page", plain(", then ".join(steps)) if steps else "Nothing to change."),
        ("Flip between sides", f"{FLIP_NAMES[duplex.flip]} ({source})"),
    ]


def facts(reading: Reading, layout: Layout) -> list[Fact]:
    rows: list[Fact] = []
    scale = reading.profile["scale"]
    if isinstance(scale, float):
        rows.append(("Print size", f"{scale:.1%} of full size"))
    if reading.fit:
        rows += cut_facts(reading.fit, layout)
    if reading.duplex:
        rows += back_facts(reading.duplex)
    return rows


def read_upload(
    front: bytes | memoryview, back: bytes | memoryview | None, piece: str, flip: str
) -> PageReading:
    """Read one or two photos; piece is a value of piece_choices, flip is empty to read it from the photos."""
    kind, _, size = piece.partition(" ")
    uncut = kind == "sheet"
    photos = {"front": front} | ({"back": back} if back is not None else {})
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for side, photo in photos.items():
            (work / side).write_bytes(photo)
        try:
            layout = whole_sheet(size) if uncut else load_layout(size)
            reading = read(
                Request(
                    front=work / "front",
                    back=work / "back" if back is not None else None,
                    layout=layout,
                    uncut=uncut,
                    flip=flip or None,
                    out=work,
                    profile=work / "profile.json",
                    slot_nudge=False,
                )
            )
        except (LayoutError, MixedSheetsError, ReadError) as err:
            return PageReading(json.dumps({"complete": False, "problems": [plain(str(err))]}), {})
        overlays = {side: (work / f"overlay-{side}.jpg").read_bytes() for side in photos}
    summary = {
        "complete": reading.written,
        "found": {"front": len(reading.front), "back": len(reading.back) if back is not None else None},
        "facts": facts(reading, layout),
        "problems": [plain(warning) for warning in reading.warnings],
        "profile": reading.profile,
    }
    return PageReading(json.dumps(summary), overlays)
