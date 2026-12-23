"""Fit where the cutter cut the grid of cards against the layout's design."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from cutsheet.cards import Card, card_geometry
from cutsheet.layouts import Layout


class MixedSheetsError(Exception):
    """Two cards landed in one grid slot: the photo mixes sheets or the layout is wrong."""


@dataclass(frozen=True)
class LayoutFit:
    margin_x: float
    margin_y: float
    col_gap: float
    row_gap: float
    card_width: float
    card_height: float
    turn_deg: float
    grid_turn_deg: float
    scale: float
    shift_x: float
    shift_y: float
    cards_used: int


def assign_slots(cards: list[Card], layout: Layout) -> list[tuple[int, int]]:
    """Grid slot (col, row) of each card: the nearest designed slot centre."""
    taken: set[tuple[int, int]] = set()
    slots = []
    for card in cards:
        center = card_geometry(card.corners_in).center
        col = round((center[0] - layout.margin_x - layout.card_w / 2) / (layout.card_w + layout.col_gap))
        row = round((center[1] - layout.margin_y - layout.card_h / 2) / (layout.card_h + layout.row_gap))
        col, row = min(max(col, 0), layout.cols - 1), min(max(row, 0), layout.rows - 1)
        if (col, row) in taken:
            raise MixedSheetsError(
                f"two cards read as grid column {col + 1} row {row + 1}; check the layout (--layout). "
                "Photograph each sheet's cards on their own, spaced apart."
            )
        taken.add((col, row))
        card.slot = (col, row)
        slots.append((col, row))
    return slots


def fit_layout(cards: list[Card], layout: Layout) -> LayoutFit | None:
    """Fit top-left corner of slot (col,row) = origin + col*step_x + row*step_y over the cards read."""
    slots = assign_slots(cards, layout)
    if len({c for c, _ in slots}) < 2 or len({r for _, r in slots}) < 2 or len(cards) < 3:
        return None
    a = np.array([[1, col, row] for col, row in slots], float)
    b = np.array([card.corners_in[0] for card in cards])
    origin, step_x, step_y = np.linalg.lstsq(a, b, rcond=None)[0]
    geoms = [card_geometry(c.corners_in) for c in cards]
    width = float(np.mean([g.width for g in geoms]))
    height = float(np.mean([g.height for g in geoms]))
    across = math.atan2(step_x[1], step_x[0])
    down = math.atan2(-step_y[0], step_y[1])
    return LayoutFit(
        margin_x=float(origin[0]),
        margin_y=float(origin[1]),
        col_gap=float(np.linalg.norm(step_x)) - width,
        row_gap=float(np.linalg.norm(step_y)) - height,
        card_width=width,
        card_height=height,
        turn_deg=float(np.mean([g.angle_deg for g in geoms])),
        grid_turn_deg=math.degrees(across + down) / 2,
        scale=float((layout.card_w / width + layout.card_h / height) / 2),
        shift_x=float(origin[0]) - layout.margin_x,
        shift_y=float(origin[1]) - layout.margin_y,
        cards_used=len(cards),
    )
