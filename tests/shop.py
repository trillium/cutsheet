"""Photos of one pretend shop's cut of the letter sheet, shared by the reading tests."""

from __future__ import annotations

import cv2
import numpy as np
from photo_sim import Cut, card_face, photograph, render_page

from cutsheet.layouts import PAPERS
from cutsheet.sheet import Sheet

PLANTED = {"margin_x": 0.537, "margin_y": 0.229, "col_gap": 0.5, "row_gap": 0.125, "turn_deg": 0.18}
BACK_OFFSET = (0.028, 0.015)
# The cuts are laid on the table row by row, three across and so four down, in a photo of this size.
PHOTO_SIZE, PHOTO_COLS, PHOTO_ROWS = (4608, 3456), 3, 4


def card_in_photo(center):
    """The row and column, as r2c1, of the sheet's card that lies at this pixel of a shop photo."""
    across = int(center[0] // (PHOTO_SIZE[0] / PHOTO_COLS))
    down = int(center[1] // (PHOTO_SIZE[1] / PHOTO_ROWS))
    row, col = divmod(down * PHOTO_COLS + across, 2)
    return f"r{row + 1}c{col + 1}"


def photograph_shop(letter_pdf, out):
    """Write the front photo and every kind of back photo into out."""
    sheet = Sheet.for_size(*PAPERS["8.5x11"])
    size = (sheet.width_in, sheet.height_in)
    front, back = render_page(letter_pdf, 0), render_page(letter_pdf, 1)
    cuts = []
    for row in range(5):
        for col in range(2):
            step = np.array([col * (3.5 + PLANTED["col_gap"]), row * (2.0 + PLANTED["row_gap"])])
            t = np.radians(PLANTED["turn_deg"])
            turned = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]]) @ step
            cuts.append(
                Cut(
                    np.array([PLANTED["margin_x"], PLANTED["margin_y"]]) + turned,
                    3.5,
                    2.0,
                    PLANTED["turn_deg"],
                )
            )
    kw = dict(px_per_in=270, size=PHOTO_SIZE, cols=PHOTO_COLS)
    front_scales = []
    angles = [0, 180, 8, 188, -6, 172, 3, 183, -10, 175]
    turned = [a + 180 for a in angles]  # the long-side turn of a left-right shop shows the codes upside down
    # The phone stays put between photos (same seed), and each card is turned over where it lay.
    cv2.imwrite(
        str(out / "front.jpg"),
        photograph(
            [card_face(c, front, size, "front") for c in cuts],
            seed=7,
            angles=angles,
            scales=front_scales,
            **kw,
        ),
    )
    np.save(out / "front-scales.npy", front_scales)
    cv2.imwrite(
        str(out / "back.jpg"),
        photograph(
            [card_face(c, back, size, "back", "top-bottom", BACK_OFFSET) for c in cuts],
            seed=7,
            angles=angles,
            **kw,
        ),
    )
    cv2.imwrite(
        str(out / "back-left-right.jpg"),
        photograph(
            [card_face(c, back, size, "back", "left-right", BACK_OFFSET) for c in cuts],
            seed=7,
            angles=turned,
            **kw,
        ),
    )
    cv2.imwrite(
        str(out / "back-short-side.jpg"),
        photograph(
            [card_face(c, back, size, "back", "top-bottom", BACK_OFFSET) for c in cuts],
            seed=7,
            angles=turned,
            **kw,
        ),
    )
    # Cards laid out again at random instead of turned where they lay.
    cv2.imwrite(
        str(out / "back-rearranged.jpg"),
        photograph([card_face(c, back, size, "back", "top-bottom", BACK_OFFSET) for c in cuts], seed=8, **kw),
    )
    cv2.imwrite(
        str(out / "front-two.jpg"),
        photograph([card_face(c, front, size, "front") for c in cuts[:2]], seed=9, **kw),
    )
