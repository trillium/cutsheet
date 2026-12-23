"""Intent (the ask: fit the back's turn as well as its shift from the matched cards and put it in the
profile, and read one photo per side of a whole uncut sheet): at turns of 0, 0.15 and 0.3 degrees,
applying the profile's turn and shift leaves every corner under 0.002 in from the front."""

import json

import cv2
import numpy as np
import pytest
from photo_sim import SHEET_DPI, Cut, card_face, photograph, render_page

from cutsheet.cli import main

PAGE = (8.5, 11.0)
CENTRE = np.array([4.25, 5.5])
# How the printer misplaces the back page's art: shift right, shift down (in), turn clockwise (deg).
PRINT_ERRORS = {
    "no turn": (0.030, -0.020, 0.0),
    "0.15 degrees": (-0.055, 0.040, -0.15),
    "0.3 degrees": (0.012, 0.008, 0.30),
}
CUTS = [
    Cut((0.771 + col * 3.512, 0.525 + row * 2.006), 3.5, 2.0, 0.0) for row in range(5) for col in range(2)
]
ANGLES = [0, 180, 8, 188, -6, 172, 3, 183, -10, 175]
LIMIT_IN = 0.002


def turn(deg):
    t = np.radians(deg)
    return np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])


def move(points, dx, dy, deg):
    """Turn points about the page centre, then shift them."""
    return (points - CENTRE) @ turn(deg).T + CENTRE + [dx, dy]


def misprinted(raster, error):
    """The back page as this printer lays it on the paper."""
    linear = turn(error[2])
    pixels = np.array([[SHEET_DPI, 0, -0.5], [0, SHEET_DPI, -0.5], [0, 0, 1]])
    inches = np.eye(3)
    inches[:2, :2], inches[:2, 2] = linear, CENTRE - linear @ CENTRE + error[:2]
    matrix = pixels @ inches @ np.linalg.inv(pixels)
    return cv2.warpPerspective(raster, matrix, raster.shape[::-1], flags=cv2.INTER_AREA, borderValue=255)


def miss_after_correcting(profile, error, corners):
    """Worst gap left when the back art is moved as the profile says and then printed with the error."""
    corrected = move(corners, profile["back_shift_x"], profile["back_shift_y"], profile["back_turn_deg"])
    return np.linalg.norm(move(corrected, *error) - corners, axis=1).max()


@pytest.fixture(scope="module")
def rasters(letter_pdf):
    return render_page(letter_pdf, 0), render_page(letter_pdf, 1)


@pytest.fixture(scope="module")
def front_cards(rasters, tmp_path_factory):
    path = tmp_path_factory.mktemp("turn") / "front.jpg"
    faces = [card_face(c, rasters[0], PAGE, "front") for c in CUTS]
    cv2.imwrite(str(path), photograph(faces, seed=7, angles=ANGLES))
    return path


@pytest.mark.parametrize("error", PRINT_ERRORS.values(), ids=PRINT_ERRORS.keys())
def test_cut_cards_give_the_turn_and_shift_that_close_the_gap(rasters, front_cards, tmp_path, error):
    back = misprinted(rasters[1], error)
    faces = [card_face(c, back, PAGE, "back", "top-bottom") for c in CUTS]
    cv2.imwrite(str(tmp_path / "back.jpg"), photograph(faces, seed=7, angles=ANGLES))

    code = main(
        ["read", "--front", str(front_cards), "--back", str(tmp_path / "back.jpg"), "--out", str(tmp_path)]
    )

    assert code == 0
    profile = json.loads((tmp_path / "profile.json").read_text())
    assert profile["flip"] == "top-bottom"
    # The back art sits upside down to the front, so a card's corners in it are the front's, mirrored.
    corners = np.concatenate([c.corners() for c in CUTS]) * [1, -1] + [0, PAGE[1]]
    assert miss_after_correcting(profile, error, corners) < LIMIT_IN
    assert profile["back_turn_deg"] == pytest.approx(-error[2], abs=0.02)


@pytest.mark.parametrize(
    "error, flip",
    list(zip(PRINT_ERRORS.values(), ["left-right", "top-bottom", "left-right"], strict=True)),
    ids=PRINT_ERRORS.keys(),
)
def test_one_photo_per_side_of_an_uncut_sheet_closes_the_gap(rasters, tmp_path, error, flip):
    sheet = Cut((0, 0), *PAGE)
    # Turned over along its long side where it lay, a left-right sheet keeps its way up.
    for side, raster, angle in (
        ("front", rasters[0], 92),
        ("back", misprinted(rasters[1], error), 88.5 if flip == "left-right" else 268.5),
    ):
        face = card_face(sheet, raster, PAGE, side, flip)
        photo = photograph([face], px_per_in=300, cols=1, seed=5, angles=[angle])
        cv2.imwrite(str(tmp_path / f"{side}.jpg"), photo)

    code = main(
        [
            "read",
            "--uncut",
            "--paper",
            "8.5x11",
            "--front",
            str(tmp_path / "front.jpg"),
            "--back",
            str(tmp_path / "back.jpg"),
            "--out",
            str(tmp_path),
        ]
    )

    assert code == 0
    profile = json.loads((tmp_path / "profile.json").read_text())
    assert profile["flip"] == flip
    assert miss_after_correcting(profile, error, sheet.corners()) < LIMIT_IN
    assert profile["back_turn_deg"] == pytest.approx(-error[2], abs=0.02)
    assert profile["scale"] == pytest.approx(1.0, abs=0.002)
    assert profile["margin_x"] is None and profile["col_gap"] is None


def test_an_uncut_sheet_the_printer_shrank_to_fit_is_read_and_corrected(rasters, tmp_path):
    # Fit-to-page inside quarter-inch margins: the art prints at 8 / 8.5 of its size, centred.
    scale, error = 8 / 8.5, PRINT_ERRORS["0.3 degrees"]
    sheet = Cut((0, 0), *PAGE)
    matrix = cv2.getRotationMatrix2D((rasters[0].shape[1] / 2, rasters[0].shape[0] / 2), 0, scale)
    front, back = (
        cv2.warpAffine(r, matrix, r.shape[::-1], flags=cv2.INTER_AREA, borderValue=255) for r in rasters
    )
    for side, raster, angle in (("front", front, 92), ("back", misprinted(back, error), 268.5)):
        photo = photograph(
            [card_face(sheet, raster, PAGE, side)], px_per_in=300, cols=1, seed=5, angles=[angle]
        )
        cv2.imwrite(str(tmp_path / f"{side}.jpg"), photo)

    code = main(
        [
            "read",
            "--uncut",
            "--front",
            str(tmp_path / "front.jpg"),
            "--back",
            str(tmp_path / "back.jpg"),
            "--out",
            str(tmp_path),
        ]
    )

    assert code == 0
    profile = json.loads((tmp_path / "profile.json").read_text())
    assert profile["scale"] == pytest.approx(scale, abs=0.002)
    # The correction moves the art, which the printer then shrinks about the centre and misplaces.
    art = sheet.corners() * [1, -1] + [0, PAGE[1]]
    corrected = move(art, profile["back_shift_x"], profile["back_shift_y"], profile["back_turn_deg"])
    printed = move(CENTRE + scale * (corrected - CENTRE), *error)
    assert np.linalg.norm(printed - (CENTRE + scale * (art - CENTRE)), axis=1).max() < LIMIT_IN


def test_cut_cards_read_as_an_uncut_sheet_are_refused(front_cards, tmp_path, capsys):
    code = main(["read", "--uncut", "--front", str(front_cards), "--out", str(tmp_path)])

    assert code == 2
    assert "whole 8.5x11 sheet" in capsys.readouterr().err
    assert not (tmp_path / "profile.json").exists()
