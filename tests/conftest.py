import sys
from pathlib import Path

import cv2
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from shop import photograph_shop

from cutsheet.cards import read_photo
from cutsheet.draw import build_pdf
from cutsheet.layouts import PAPERS
from cutsheet.sheet import Sheet


@pytest.fixture(scope="session")
def sheet_pdf(tmp_path_factory):
    """Path of the generated calibration PDF for a paper size, built once per worker."""
    built = {}

    def get(paper, sheet_number=None):
        if (paper, sheet_number) not in built:
            built[paper, sheet_number] = tmp_path_factory.mktemp("sheets") / f"calibration-{paper}.pdf"
            build_pdf(Sheet.for_size(*PAPERS[paper]), built[paper, sheet_number], sheet_number)
        return built[paper, sheet_number]

    return get


@pytest.fixture(scope="session")
def letter_pdf(sheet_pdf):
    return sheet_pdf("8.5x11")


@pytest.fixture(scope="module")
def shop_photos(tmp_path_factory, letter_pdf):
    out = tmp_path_factory.mktemp("photos")
    photograph_shop(letter_pdf, out)
    return out


@pytest.fixture(scope="module")
def reads(shop_photos):
    sheet = Sheet.for_size(*PAPERS["8.5x11"])
    return {
        side: read_photo(cv2.imread(str(shop_photos / f"{side}.jpg"), cv2.IMREAD_GRAYSCALE), sheet, side)
        for side in ("front", "back")
    }
