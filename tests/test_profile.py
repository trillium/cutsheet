"""Intent (the ask: read photos into a profile): the reader reports layout fit and the back's offset, writes
the profile, and never replaces a measured one after a failed read."""

import copy
import json

import numpy as np
import pytest
from shop import BACK_OFFSET, PLANTED, card_in_photo

from cutsheet.cli import main
from cutsheet.duplex import fit_duplex
from cutsheet.fit import fit_layout
from cutsheet.layouts import LAYOUTS, PAPERS
from cutsheet.output import reading_warnings
from cutsheet.sheet import Sheet


def test_profile_recovers_planted_cutter_and_duplex(shop_photos, tmp_path, capsys):
    main(
        [
            "read",
            "--front",
            str(shop_photos / "front.jpg"),
            "--back",
            str(shop_photos / "back.jpg"),
            "--out",
            str(tmp_path / "out"),
            "--profile",
            str(tmp_path / "shops" / "one.json"),
            "--slot-nudge",
        ]
    )
    profile = json.loads((tmp_path / "shops" / "one.json").read_text())

    assert set(profile) == {
        "margin_x",
        "margin_y",
        "col_gap",
        "row_gap",
        "nudge_front_x",
        "nudge_front_y",
        "nudge_back_x",
        "nudge_back_y",
        "flip",
        "scale",
        "back_shift_x",
        "back_shift_y",
        "back_turn_deg",
    }
    for key in ("margin_x", "margin_y", "col_gap", "row_gap"):
        assert profile[key] == pytest.approx(PLANTED[key], abs=0.01)
    assert profile["nudge_back_x"] == pytest.approx(BACK_OFFSET[0], abs=0.01)
    assert profile["flip"] == "top-bottom"
    # A program that counts back slots in reverse draws a back at margin_y + (rows - 1 - row) * step + nudge.
    # With the top margin at 0.229 in, the mirrored front card is 11 - 2 * 0.229 - 10.5 = 0.042 in away from
    # that, on top of the planted offset.
    assert profile["nudge_back_y"] == pytest.approx(BACK_OFFSET[1] + 0.042, abs=0.01)
    assert profile["scale"] == pytest.approx(1.0, abs=0.003)
    report = json.loads((tmp_path / "out" / "report.json").read_text())
    assert report["layout_fit"]["turn_deg"] == pytest.approx(PLANTED["turn_deg"], abs=0.05)
    assert report["layout_fit"]["grid_turn_deg"] == pytest.approx(PLANTED["turn_deg"], abs=0.05)
    assert report["layout_fit"]["shift_x"] == pytest.approx(PLANTED["margin_x"] - 0.5, abs=0.01)
    assert report["front"]["cards_found"] == 10 and report["back"]["cards_found"] == 10
    assert report["duplex"]["flip_decided_by"] == "turn-in-place"
    # The true scale of each card comes from the shot's own perspective transform.
    reported = sorted(c["photo_px_per_in"] for c in report["front"]["cards"])
    assert reported == pytest.approx(sorted(np.load(shop_photos / "front-scales.npy")), rel=0.003)
    assert (tmp_path / "out" / "overlay-front.jpg").exists()


def test_cards_not_turned_in_place_leave_the_flip_assumed_and_say_so(shop_photos, tmp_path):
    main(
        [
            "read",
            "--front",
            str(shop_photos / "front.jpg"),
            "--back",
            str(shop_photos / "back-rearranged.jpg"),
            "--out",
            str(tmp_path / "o"),
        ]
    )
    report = json.loads((tmp_path / "o" / "report.json").read_text())
    assert report["duplex"]["flip_decided_by"] == "assumed"
    assert any("--flip" in w for w in report["warnings"])


def test_unread_front_card_does_not_move_the_duplex_offset(reads):
    sheet = Sheet.for_size(*PAPERS["8.5x11"])

    missing_one = fit_duplex(reads["front"][1:], reads["back"], sheet, None)

    # The back of the unread card pairs with a neighbour 2 in or more away and is left out.
    assert missing_one.cards_dropped == 1
    assert missing_one.shift_x == pytest.approx(BACK_OFFSET[0], abs=0.01)
    assert missing_one.shift_y == pytest.approx(BACK_OFFSET[1], abs=0.01)


def test_failed_read_leaves_the_measured_profile_alone(shop_photos, tmp_path, capsys):
    measured = tmp_path / "t.json"
    measured.write_text('{"margin_x": 0.5}')

    code = main(
        [
            "read",
            "--front",
            str(shop_photos / "front-two.jpg"),
            "--out",
            str(tmp_path / "o"),
            "--profile",
            str(measured),
        ]
    )

    assert code == 1
    assert json.loads(measured.read_text()) == {"margin_x": 0.5}
    assert "NOT written" in capsys.readouterr().out


def test_one_badly_read_corner_is_left_out_of_the_fit_and_named(reads):
    # A back corner read a tenth of an inch off, as a fold or a shadow would give.
    sheet = Sheet.for_size(*PAPERS["8.5x11"])
    layout = LAYOUTS["8.5x11_5r2c"]
    fit_layout(reads["front"], layout)  # gives each front card its row and column, which the warning names
    spoiled = copy.deepcopy(reads["back"])
    spoiled[0].corners_in[0] += 0.1

    duplex = fit_duplex(reads["front"], spoiled, sheet, None)

    assert duplex.shift_x == pytest.approx(BACK_OFFSET[0], abs=0.002)
    assert duplex.shift_y == pytest.approx(BACK_OFFSET[1], abs=0.002)
    named = card_in_photo(spoiled[0].photo_center)  # turned over where it lay, so the same card on the front
    assert duplex.corners_left_out == (named,)
    warnings = reading_warnings(reads["front"], duplex, True)
    assert any(named in w and "left out" in w for w in warnings)
