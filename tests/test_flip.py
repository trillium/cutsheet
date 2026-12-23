"""Intent (the ask: read photos into a profile, its duplex flip included): turning cards where they lie
tells which way the backs flip, and a turn that contradicts their positions is warned about."""

import json

import cv2
import pytest
from photo_sim import Cut, card_face, photograph, render_page
from shop import BACK_OFFSET

from cutsheet.cards import read_photo
from cutsheet.cli import main
from cutsheet.duplex import fit_duplex
from cutsheet.layouts import PAPERS
from cutsheet.sheet import Sheet


def test_turn_in_place_photos_tell_which_way_the_shop_flips(shop_photos, tmp_path):
    for name, flip in (("back.jpg", "top-bottom"), ("back-left-right.jpg", "left-right")):
        out = tmp_path / flip
        main(
            [
                "read",
                "--front",
                str(shop_photos / "front.jpg"),
                "--back",
                str(shop_photos / name),
                "--out",
                str(out),
            ]
        )
        duplex = json.loads((out / "report.json").read_text())["duplex"]

        assert duplex["flip"] == flip
        assert duplex["flip_decided_by"] == "turn-in-place"
        assert duplex["shift_x"] == pytest.approx(BACK_OFFSET[0], abs=0.01)
        assert duplex["shift_y"] == pytest.approx(BACK_OFFSET[1], abs=0.01)


def test_short_side_turn_that_contradicts_the_positions_is_warned(shop_photos, reads):
    # Fronts of the left column and eight backs (the left column and three of the right), so the positions
    # decisively say top-bottom, while the backs were turned the way a left-right shop's would look.
    sheet = Sheet.for_size(*PAPERS["8.5x11"])
    back = read_photo(
        cv2.imread(str(shop_photos / "back-short-side.jpg"), cv2.IMREAD_GRAYSCALE), sheet, "back"
    )
    on_left = lambda card: card.corners_in[:, 0].mean() < sheet.width_in / 2  # noqa: E731
    right = [c for c in back if not on_left(c)][:3]

    duplex = fit_duplex(
        [c for c in reads["front"] if on_left(c)], [c for c in back if on_left(c)] + right, sheet, None
    )

    assert duplex.flip == "left-right"
    assert duplex.positions_favour_other_flip is True


def test_portrait_cards_turned_in_place_tell_the_flip_the_other_way_round(sheet_pdf):
    # A portrait card turned over its long side reads upright for a left-right shop; landscape is the reverse.
    sheet = Sheet.for_size(*PAPERS["13x19"])
    size = (sheet.width_in, sheet.height_in)
    front, back = render_page(sheet_pdf("13x19"), 0), render_page(sheet_pdf("13x19"), 1)
    cuts = [Cut((3.0, 4.0), 2.0, 3.5, 0.2), Cut((8.0, 10.0), 2.0, 3.5, 0.2), Cut((5.0, 13.0), 2.0, 3.5, 0.2)]
    angles = [2, 183, -5]
    kw = dict(cols=3, size=(3600, 2700), seed=4)
    front_reads = read_photo(
        photograph([card_face(c, front, size, "front") for c in cuts], angles=angles, **kw), sheet, "front"
    )
    for flip, back_angles in (("top-bottom", [a + 180 for a in angles]), ("left-right", angles)):
        faces = [card_face(c, back, size, "back", flip) for c in cuts]
        back_reads = read_photo(photograph(faces, angles=back_angles, **kw), sheet, "back")

        duplex = fit_duplex(front_reads, back_reads, sheet, None)

        assert (duplex.flip, duplex.flip_decided_by) == (flip, "turn-in-place")


def test_square_cards_do_not_claim_a_flip_their_turning_cannot_show(tmp_path, letter_pdf):
    # A square card has no long side, so how it was turned over says nothing about the flip.
    (tmp_path / "square.json").write_text(
        json.dumps({"paper": [8.5, 11], "cols": 2, "rows": 3, "card": [2.5, 2.5], "gap": [0.5, 0.5]})
    )
    cuts = [Cut((1.5 + col * 3, 1.25 + row * 3), 2.5, 2.5) for row in range(3) for col in range(2)]
    angles = [2, 183, -5, 176, 4, 181]
    for side, page in (("front", 0), ("back", 1)):
        raster = render_page(letter_pdf, page)
        faces = [card_face(c, raster, (8.5, 11), side, "left-right") for c in cuts]
        cv2.imwrite(str(tmp_path / f"{side}.jpg"), photograph(faces, seed=7, angles=angles))

    code = main(
        [
            "read",
            "--layout",
            str(tmp_path / "square.json"),
            "--front",
            str(tmp_path / "front.jpg"),
            "--back",
            str(tmp_path / "back.jpg"),
            "--out",
            str(tmp_path / "out"),
        ]
    )

    assert code == 0
    report = json.loads((tmp_path / "out" / "report.json").read_text())
    assert report["duplex"]["flip_decided_by"] == "assumed"
    assert any("--flip" in warning for warning in report["warnings"])
