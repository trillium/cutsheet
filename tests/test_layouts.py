"""Intent (the ask: let people pass their own layout, and keep folder names and the nudge out of the core
output): a layout file drives both commands, and a default read writes only its own output folder."""

import json

import cv2
import pypdfium2 as pdfium
import pytest
from photo_sim import Cut, card_face, photograph, render_page

from cutsheet.cli import main

# A 2.5 x 3.5 in playing-card grid on 9 x 12 paper, which no built-in layout has.
OWN = {"paper": [9, 12], "cols": 2, "rows": 2, "card": [2.5, 3.5], "gap": [0.4, 0.3]}


def test_a_layout_file_makes_its_sheet_and_reads_its_cut(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "own.json").write_text(json.dumps(OWN))

    assert main(["sheets", "--layout", "own.json", "--out", "sheets"]) == 0
    pdf = tmp_path / "sheets" / "calibration-9x12.pdf"
    assert pdfium.PdfDocument(str(pdf))[0].get_size() == (648, 864)

    # Centred on the paper the grid starts at (1.8, 2.35); this cutter is 0.04 right and 0.03 up of that.
    cuts = [Cut((1.84 + col * 2.9, 2.32 + row * 3.8), 2.5, 3.5) for row in range(2) for col in range(2)]
    raster = render_page(pdf, 0)
    faces = [card_face(c, raster, (9, 12), "front") for c in cuts]
    cv2.imwrite(
        "front.jpg", photograph(faces, cols=2, size=(3200, 2800), px_per_in=260, angles=[2, 182, -4, 176])
    )
    before = {p.name for p in tmp_path.iterdir()}

    assert main(["read", "--front", "front.jpg", "--layout", "own.json"]) == 0

    assert {p.name for p in tmp_path.iterdir()} - before == {"cutsheet-read"}
    profile = json.loads((tmp_path / "cutsheet-read" / "profile.json").read_text())
    assert not any(key.startswith("nudge") for key in profile)
    assert profile["margin_x"] == pytest.approx(1.84, abs=0.01)
    assert profile["margin_y"] == pytest.approx(2.32, abs=0.01)
    assert profile["col_gap"] == pytest.approx(0.4, abs=0.01)
    assert profile["row_gap"] == pytest.approx(0.3, abs=0.01)
    assert profile["flip"] is None and profile["back_turn_deg"] is None


@pytest.mark.parametrize(
    "change, message",
    [
        ({"cols": 1}, '"cols" must be a whole number, 2 or more'),
        ({"card": [5, 3.5]}, "do not fit"),
        ({"gap": "wide"}, '"gap" must be two numbers'),
    ],
)
def test_a_layout_file_that_cannot_work_is_refused_with_the_reason(tmp_path, capsys, change, message):
    (tmp_path / "own.json").write_text(json.dumps(OWN | change))

    code = main(["sheets", "--layout", str(tmp_path / "own.json"), "--out", str(tmp_path / "sheets")])

    assert code == 2
    assert message in capsys.readouterr().err
    assert not (tmp_path / "sheets").exists()


def test_paper_too_big_for_the_codes_is_refused(tmp_path, capsys):
    assert main(["sheets", "--paper", "24x36", "--out", str(tmp_path)]) == 2
    assert "1000 codes" in capsys.readouterr().err
