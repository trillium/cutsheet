"""Intent (the original ask of this tool): a photo of a cut card clearly shows which part of the sheet
it came from."""

import numpy as np
import pytest
from photo_sim import Cut, card_face, photograph, render_page

from cutsheet.cards import read_photo
from cutsheet.layouts import PAPERS
from cutsheet.sheet import Sheet

# 13x19 uses the 1/2 in pitch (about half the codes per card) and its 5x5 layout cuts portrait cards.
CASES = [
    ("8.5x11", [Cut((1.0, 2.0), 3.5, 2.0, 0.2), Cut((4.3, 6.1), 3.5, 2.0, 0.2)]),
    ("8.5x11 numbered", [Cut((1.0, 2.0), 3.5, 2.0, 0.2), Cut((4.3, 6.1), 3.5, 2.0, 0.2)]),
    ("13x19", [Cut((3.0, 4.0), 2.0, 3.5, 0.2), Cut((8.0, 10.0), 2.0, 3.5, 0.2)]),
]


@pytest.mark.parametrize("paper, cuts", CASES, ids=[c[0] for c in CASES])
def test_cut_card_corners_come_back_in_sheet_inches(sheet_pdf, paper, cuts):
    # A numbered sheet carries pale text in the gap rows the edge walks follow.
    number = 2 if paper.endswith("numbered") else None
    paper = paper.split()[0]
    sheet = Sheet.for_size(*PAPERS[paper])
    raster = render_page(sheet_pdf(paper, number), 0)
    faces = [card_face(c, raster, (sheet.width_in, sheet.height_in), "front") for c in cuts]
    # One card lies about upside down, the other about upright.
    photo = photograph(faces, cols=2, size=(3200, 2400), seed=5, angles=[183, 2])

    found = read_photo(photo, sheet, "front")

    assert len(found) == 2
    for card in found:
        truth = min(
            (c.corners() for c in cuts), key=lambda t: np.linalg.norm(t.mean(0) - card.corners_in.mean(0))
        )
        assert np.abs(card.corners_in - truth).max() < 0.005
