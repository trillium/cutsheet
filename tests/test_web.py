"""Intent (the ask: a page where anyone can read a photo of the sheet, front and back): the page's entry
says in plain words what the reader measured, and what to do when a photo is the wrong one."""

import json
import re

import cv2
import numpy as np
import pytest
from photo_sim import Cut, card_face, photograph, render_page
from shop import BACK_OFFSET, PLANTED

from cutsheet.web import read_upload

LETTER_CARDS, LETTER_SHEET = "cards 8.5x11_5r2c", "sheet 8.5x11"


@pytest.fixture(scope="module")
def whole_sheet_photos(letter_pdf):
    """One photo per side of an uncut letter sheet, in the shape a phone held upright takes."""
    photos = {}
    for page, side in enumerate(("front", "back")):
        face = card_face(Cut((0, 0), 8.5, 11), render_page(letter_pdf, page), (8.5, 11), side)
        # In this shot of the back, nine codes pass for front codes; six are enough to try for a card.
        # PNG keeps them all: a second JPEG pass loses some.
        shot = photograph([face], px_per_in=260, size=(3024, 4032), cols=1, tilt=0.03, seed=9, angles=[-4])
        photos[side] = cv2.imencode(".png", shot)[1].tobytes()
    return photos


def numbers(text):
    return [float(n) for n in re.findall(r"\d+\.\d+", text)]


def test_both_sides_of_cut_cards_give_the_cut_and_the_way_to_move_the_back(shop_photos):
    front, back = ((shop_photos / f"{side}.jpg").read_bytes() for side in ("front", "back"))

    reading = read_upload(front, back, LETTER_CARDS, "")

    summary = json.loads(reading.summary)
    facts = dict(summary["facts"])
    assert summary["complete"] and summary["problems"] == []
    assert summary["found"] == {"front": 10, "back": 10}
    planned = [0.5, 0.25]  # two 3.5 in cards 0.5 in apart, and five 2 in cards 0.125 in apart, centred
    corner = [PLANTED["margin_x"], PLANTED["margin_y"], *planned]
    assert numbers(facts["First card's corner"]) == pytest.approx(corner, abs=0.01)
    assert facts["Turn of the cut"].endswith("° clockwise")
    assert numbers(facts["Turn of the cut"]) == pytest.approx([PLANTED["turn_deg"]], abs=0.05)
    move = re.search(r"move it (\S+) in right and (\S+) in down\.", facts["To line up the back page"], re.I)
    assert [float(n) for n in move.groups()] == pytest.approx(BACK_OFFSET, abs=0.01)
    assert facts["Flip between sides"] == "Top to bottom (read from the photos)"
    for side in ("front", "back"):
        picture = cv2.imdecode(np.frombuffer(reading.overlays[side], np.uint8), cv2.IMREAD_COLOR)
        assert picture.shape == (3456, 4608, 3)  # the photo's own size


def test_swapped_photos_are_named_and_nothing_is_measured_from_them(whole_sheet_photos):
    reading = read_upload(whole_sheet_photos["back"], whole_sheet_photos["front"], LETTER_SHEET, "")

    summary = json.loads(reading.summary)
    assert not summary["complete"]
    assert summary["found"] == {"front": 0, "back": 0} and summary["facts"] == []
    assert "The front photo reads as the back sheet; are the photos swapped?" in summary["problems"]


@pytest.mark.parametrize(
    "photos, piece, advice",
    [
        (("front.jpg", None), LETTER_SHEET, "if these are cut cards, read them as cut cards."),
        (("front.jpg", "back-rearranged.jpg"), LETTER_CARDS, "Choose the flip yourself if the backs differ."),
    ],
    ids=["cut cards read as a sheet", "cards not turned where they lay"],
)
def test_advice_names_the_choice_and_no_command_line_flag(shop_photos, photos, piece, advice):
    front, back = ((shop_photos / name).read_bytes() if name else None for name in photos)

    problems = json.loads(read_upload(front, back, piece, "").summary)["problems"]

    assert any(problem.endswith(advice) for problem in problems)
    assert not any("--" in problem for problem in problems)
