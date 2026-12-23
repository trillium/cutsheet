"""Read the photos of one sheet, cut into cards or whole, and write the report and the profile."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from cutsheet.arrays import Gray
from cutsheet.cards import Card, card_geometry, read_photo
from cutsheet.duplex import Duplex, fit_duplex
from cutsheet.fit import LayoutFit, fit_layout
from cutsheet.layouts import Layout
from cutsheet.output import card_report, draw_overlay, reading_warnings
from cutsheet.profile import Profile, build_profile, slot_nudges
from cutsheet.sheet import Sheet

# A printer that fits the page inside its margins shrinks the art, so the paper reads up to this much
# larger than the art in each direction, by the same share. A cut card reads less than half the size.
UNCUT_TOLERANCE = 0.15
UNCUT_UNEVEN = 0.02


class ReadError(Exception):
    """A photo that cannot be read at all."""


@dataclass(frozen=True)
class Request:
    front: Path
    back: Path | None
    layout: Layout
    uncut: bool
    flip: str | None
    out: Path
    profile: Path
    slot_nudge: bool


@dataclass(frozen=True)
class Reading:
    front: list[Card]
    back: list[Card]
    fit: LayoutFit | None
    duplex: Duplex | None
    warnings: list[str]
    profile: Profile
    written: bool


def load_gray(path: Path) -> Gray:
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ReadError(f"cannot read photo {path}")
    return np.asarray(img, np.uint8)


def check_uncut(cards: list[Card], sheet: Sheet, side: str) -> None:
    if not cards:
        return
    g = card_geometry(cards[0].corners_in)
    wide, tall = g.width / sheet.width_in, g.height / sheet.height_in
    if (
        len(cards) > 1
        or max(abs(wide - 1), abs(tall - 1)) > UNCUT_TOLERANCE
        or abs(wide - tall) > UNCUT_UNEVEN
    ):
        raise ReadError(
            f"the {side} photo does not show one whole {sheet.paper} sheet; "
            "if these are cut cards, read them as cut cards (leave out --uncut)"
        )


def uncut_scale(cards: list[Card], sheet: Sheet) -> float | None:
    if not cards:
        return None
    g = card_geometry(cards[0].corners_in)
    return (sheet.width_in / g.width + sheet.height_in / g.height) / 2


def read(request: Request) -> Reading:
    layout = request.layout
    sheet = Sheet.for_size(layout.paper_w, layout.paper_h)
    grays = {"front": load_gray(request.front)}
    if request.back:
        grays["back"] = load_gray(request.back)
    cards = {side: read_photo(gray, sheet, side) for side, gray in grays.items()}
    front, back = cards["front"], cards.get("back", [])

    warnings = []
    for side, gray in grays.items():
        other = "back" if side == "front" else "front"
        if not cards[side] and read_photo(gray, sheet, other):
            warnings.append(f"the {side} photo reads as the {other} sheet; are the photos swapped?")

    fit, scale = None, None
    if request.uncut:
        for side, found in cards.items():
            check_uncut(found, sheet, side)
        scale = uncut_scale(front, sheet)
    elif front:
        fit = fit_layout(front, layout)
        scale = fit.scale if fit else None
    duplex = fit_duplex(front, back, sheet, request.flip)

    measured = bool(front) if request.uncut else fit is not None
    if not front:
        warnings.append("no card was read in the front photo")
    elif not measured:
        warnings.append(
            "the cut could not be measured: that needs three cards across at least two columns and two rows; "
            "if this is a whole uncut sheet, read it as one (--uncut)"
        )
    warnings += reading_warnings(front + back, duplex, request.back is not None)

    profile = build_profile(fit, duplex, scale)
    if request.slot_nudge:
        profile |= slot_nudges(layout, fit, duplex)
    # A partial read must never replace a measured profile with nulls.
    written = measured and (duplex is not None or request.back is None)
    reading = Reading(front, back, fit, duplex, warnings, profile, written)
    save(request, sheet, grays, reading)
    return reading


def save(request: Request, sheet: Sheet, grays: dict[str, Gray], reading: Reading) -> None:
    request.out.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {"paper": sheet.paper, "uncut": request.uncut}
    if not request.uncut:
        report["layout"] = request.layout.name
    for side, gray in grays.items():
        found = reading.front if side == "front" else reading.back
        report[side] = {"cards_found": len(found), "cards": [card_report(c) for c in found]}
        draw_overlay(gray, found, request.out / f"overlay-{side}.jpg")
    report["layout_fit"] = asdict(reading.fit) if reading.fit else None
    report["duplex"] = asdict(reading.duplex) if reading.duplex else None
    report["warnings"] = reading.warnings
    report["profile"] = reading.profile
    report["profile_written"] = reading.written
    (request.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if reading.written:
        request.profile.parent.mkdir(parents=True, exist_ok=True)
        request.profile.write_text(json.dumps(reading.profile, indent=2) + "\n")
