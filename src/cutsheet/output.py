"""The overlay pictures, the per-card report and the warnings a reading prints."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from cutsheet.arrays import Gray
from cutsheet.cards import Card, card_geometry, to_photo
from cutsheet.duplex import MAX_CORNER_MISS_IN, MAX_PAIR_MISS_IN, Duplex

MIN_PX_PER_IN = 220


def draw_overlay(gray: Gray, cards: list[Card], path: Path) -> None:
    img = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    thick = max(2, gray.shape[1] // 1000)
    for card in cards:
        quad = to_photo(card.homography, card.corners_in).astype(np.int32)
        cv2.polylines(img, [quad], True, (0, 220, 0), thick, cv2.LINE_AA)
        for p in quad:
            cv2.circle(img, (int(p[0]), int(p[1])), thick * 3, (0, 0, 255), -1, cv2.LINE_AA)
        if not card.slot:
            continue
        label = f"r{card.slot[1] + 1}c{card.slot[0] + 1}"
        x, y = (int(v) for v in quad.mean(0))
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(img, label, (x - 30 * thick, y), font, 1.2 * thick, (0, 200, 255), thick * 2, cv2.LINE_AA)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 88])


def card_report(card: Card) -> dict[str, object]:
    g = card_geometry(card.corners_in)
    return {
        "slot": {"col": card.slot[0] + 1, "row": card.slot[1] + 1} if card.slot else None,
        "side": card.side,
        "codes_read": card.codes,
        "corners_in": {
            k: [round(float(v), 4) for v in p]
            for k, p in zip(("tl", "tr", "br", "bl"), card.corners_in, strict=True)
        },
        "width_in": round(g.width, 4),
        "height_in": round(g.height, 4),
        "angle_deg": round(g.angle_deg, 3),
        "photo_px_per_in": round(card.px_per_in, 1),
    }


def reading_warnings(cards: list[Card], duplex: Duplex | None, has_back: bool) -> list[str]:
    warnings = []
    if has_back and duplex is None:
        warnings.append("the back photo gave no usable duplex offset; no profile was written")
    if duplex and duplex.cards_dropped:
        warnings.append(
            f"{duplex.cards_dropped} back card(s) had no front card within {MAX_PAIR_MISS_IN} in "
            "and were left out; check that every front card was read"
        )
    if duplex and duplex.corners_left_out:
        cards_named = ", ".join(sorted(set(duplex.corners_left_out)))
        warnings.append(
            f"{len(duplex.corners_left_out)} badly read corner(s) were left out of the back's fit "
            f"({cards_named}); check the overlay pictures"
        )
    if duplex and duplex.fit_residual_in > MAX_CORNER_MISS_IN:
        warnings.append(
            f"the back's corners fit only to within {duplex.fit_residual_in:.3f} in; "
            "check the overlay pictures and retake the photos"
        )
    low = [c.px_per_in for c in cards if c.px_per_in < MIN_PX_PER_IN]
    if low:
        warnings.append(
            f"photo is {min(low):.0f} px per inch; {MIN_PX_PER_IN} or more reads reliably, "
            "160 read nothing in testing"
        )
    if duplex and duplex.positions_favour_other_flip:
        warnings.append(
            "the cards' positions fit the other flip better than the turn-in-place read did; "
            "check that each card was turned along its long side, or choose the flip yourself (--flip)"
        )
    if duplex and duplex.flip_decided_by == "assumed":
        warnings.append(
            "the flip could not be read: it needs oblong cards turned over where they lay, and their "
            "positions fit either flip, so it is assumed top-bottom. "
            "Choose the flip yourself (--flip) if the backs differ."
        )
    return warnings
