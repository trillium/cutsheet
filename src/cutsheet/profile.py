"""The profile: what a layout program needs to know about one printer and cutter."""

from __future__ import annotations

from cutsheet.duplex import Duplex
from cutsheet.fit import LayoutFit
from cutsheet.layouts import Layout

Profile = dict[str, float | str | None]


def slot_frame_term(layout: Layout, fit: LayoutFit, flip: str) -> tuple[float, float]:
    """Gap between the flipped front card and a back placed by counting slots from the other side.

    A program that draws a back at margin + (count - 1 - index) * step + nudge lands on the mirrored
    position only when the margins are centred; an off-centre cut leaves this much on the flipped axis.
    """
    grid_w = (layout.cols - 1) * (fit.card_width + fit.col_gap) + fit.card_width
    grid_h = (layout.rows - 1) * (fit.card_height + fit.row_gap) + fit.card_height
    if flip == "top-bottom":
        return 0.0, layout.paper_h - 2 * fit.margin_y - grid_h
    return layout.paper_w - 2 * fit.margin_x - grid_w, 0.0


def rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def build_profile(fit: LayoutFit | None, duplex: Duplex | None, scale: float | None) -> Profile:
    return {
        "margin_x": rounded(fit.margin_x if fit else None),
        "margin_y": rounded(fit.margin_y if fit else None),
        "col_gap": rounded(fit.col_gap if fit else None),
        "row_gap": rounded(fit.row_gap if fit else None),
        "flip": duplex.flip if duplex else None,
        "scale": rounded(scale),
        "back_shift_x": rounded(duplex.shift_x if duplex else None),
        "back_shift_y": rounded(duplex.shift_y if duplex else None),
        "back_turn_deg": rounded(duplex.turn_deg if duplex else None),
    }


def slot_nudges(layout: Layout, fit: LayoutFit | None, duplex: Duplex | None) -> Profile:
    """Per-side nudges for a program that places cards at margins and counts back slots in reverse."""
    back: tuple[float, float] | None = None
    if fit and duplex:
        term = slot_frame_term(layout, fit, duplex.flip)
        back = duplex.shift_x + term[0], duplex.shift_y + term[1]
    return {
        # Margins are where the cutter really cut, so the front needs no further nudge.
        "nudge_front_x": 0.0 if fit else None,
        "nudge_front_y": 0.0 if fit else None,
        "nudge_back_x": rounded(back[0] if back else None),
        "nudge_back_y": rounded(back[1] if back else None),
    }
