"""Intent (the ask: make sheets, with the paper and card size table): a two-page PDF per paper size of
the table, one vector path per code, codes under 1000."""

import cv2
import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
import pytest
from pdf_reading import text_runs
from photo_sim import render_page

from cutsheet.cli import main
from cutsheet.draw import build_pdf
from cutsheet.layouts import PAPERS
from cutsheet.sheet import Sheet, dictionary


def test_every_paper_of_the_table_stays_under_the_code_limit():
    # Both code families hold 1000 codes.
    assert {"8.5x11", "13x19"} <= set(PAPERS)
    assert all(Sheet.for_size(*size).code_count < 1000 for size in PAPERS.values())


@pytest.mark.parametrize(
    "paper, pitch, codes",
    [("8.5x11", 1 / 3, 858), ("11x17", 0.5, 748), ("12x18", 0.5, 864), ("13x19", 0.5, 988)],
)
def test_pitch_and_code_count(paper, pitch, codes):
    sheet = Sheet.for_size(*PAPERS[paper])
    assert sheet.pitch_in == pytest.approx(pitch)
    assert sheet.code_count == codes
    assert sheet.code_count < 1000


@pytest.mark.parametrize(
    "paper, width_in, height_in, codes",
    [("8.5x11", 8.5, 11, 858), ("11x17", 11, 17, 748), ("12x18", 12, 18, 864), ("13x19", 13, 19, 988)],
)
def test_pdf_has_front_and_back_with_one_path_per_code(sheet_pdf, paper, width_in, height_in, codes):
    doc = pdfium.PdfDocument(str(sheet_pdf(paper)))
    assert len(doc) == 2
    for page in doc:
        assert page.get_size() == (width_in * 72, height_in * 72)
        assert len(list(page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH]))) == codes
    front, back = (page.get_textpage().get_text_range() for page in doc)
    assert (
        "FRONT" in front
        and "4x4_1000" in front
        and f"pitch {'1/3' if paper == '8.5x11' else '0.5'} in" in front
    )
    assert "BACK" in back and "5x5_1000" in back


def test_numbered_sheets_of_one_paper_get_their_own_files(tmp_path):
    for number in (1, 2):
        assert (
            main(["sheets", "--out", str(tmp_path), "--paper", "12x18", "--sheet-number", str(number)]) == 0
        )
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "calibration-12x18-no1.pdf",
        "calibration-12x18-no2.pdf",
    ]


def test_code_labels_are_gray_and_4_2_pt(letter_pdf):
    labels = [run for run in text_runs(letter_pdf) if "," in run.text]

    assert len(labels) == 8 * 10
    assert all(abs(run.size - 4.2) < 0.01 for run in labels)
    assert all(run.gray == 0x9E for run in labels)  # 62% gray


def test_every_cut_card_carries_the_pale_sheet_number(tmp_path):
    path = tmp_path / "numbered.pdf"
    build_pdf(Sheet.for_size(8.5, 11), path, sheet_number=2)

    numbers = [run for run in text_runs(path) if run.text == "No. 2"]

    assert numbers and all(run.gray in (0xD8, 0xD9) for run in numbers)  # 85% gray
    # Slide a window of the smallest supported card, 2 x 2 in, over the page: each holds a whole number.
    for x in range(0, int((8.5 - 2.0) * 4) + 1):
        for y in range(0, int((11 - 2.0) * 4) + 1):
            x0, y0 = x / 4 * 72, y / 4 * 72
            assert any(
                n.left >= x0 and n.right <= x0 + 2.0 * 72 and n.top >= y0 and n.bottom <= y0 + 2.0 * 72
                for n in numbers
            ), (x, y)


def test_touching_black_cells_leave_no_white_seam(letter_pdf):
    # Intent (the ask: make sheets): each code prints as solid black cells the reader can decode.
    sheet, dpi = Sheet.for_size(8.5, 11), 1200
    raster = render_page(letter_pdf, 0, dpi=dpi)
    d = dictionary("front")
    seams = []
    for code_id in range(0, sheet.code_count, 11):
        black = cv2.aruco.generateImageMarker(d, code_id, d.markerSize + 2) < 128
        x0, y0 = sheet.code_corners_in(code_id)[0]
        if x0 + sheet.code_in > sheet.width_in:  # the last column of codes runs off the paper
            continue
        cell = sheet.code_in / len(black)
        for row, col in zip(*np.nonzero(black[:-1] & black[1:]), strict=True):
            x, y = (x0 + (col + 0.5) * cell) * dpi, (y0 + (row + 1) * cell) * dpi
            seams.append(raster[int(y) - 1 : int(y) + 2, int(x)].max())

    assert len(seams) > 500 and max(seams) < 60
