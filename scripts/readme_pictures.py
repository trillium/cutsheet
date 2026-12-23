"""Make the README's three pictures and print its example reading, from a simulated shop cut.

uv run python scripts/readme_pictures.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from photo_sim import SHEET_DPI, Cut, card_face, photograph, render_page  # noqa: E402

from cutsheet.arrays import Gray  # noqa: E402
from cutsheet.cli import main as cutsheet  # noqa: E402

PAGE = (8.5, 11.0)
# Where the pretend shop cut, and how far it laid the back art off: right, down (in), clockwise (deg).
MARGIN, GAP, CUT_TURN = (0.771, 0.525), (0.012, 0.006), 0.3
BACK_ERROR = (0.012, 0.008, 0.30)
ANGLES = [0, 180, 8, 188, -6, 172, 3, 183, -10, 175]


def cuts() -> list[Cut]:
    t = np.radians(CUT_TURN)
    turn = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    return [
        Cut(np.array(MARGIN) + turn @ [col * (3.5 + GAP[0]), row * (2 + GAP[1])], 3.5, 2.0, CUT_TURN)
        for row in range(5)
        for col in range(2)
    ]


def misprinted(raster: Gray) -> Gray:
    dx, dy, deg = BACK_ERROR
    size = (raster.shape[1], raster.shape[0])
    matrix = np.asarray(cv2.getRotationMatrix2D((size[0] / 2, size[1] / 2), -deg, 1.0), np.float64)
    matrix[:, 2] += np.array([dx, dy]) * SHEET_DPI
    moved = cv2.warpAffine(raster, matrix, size, flags=cv2.INTER_AREA, borderValue=(255,))
    return np.asarray(moved, np.uint8)


def shrink(image: Gray, width: int) -> Gray:
    size = (width, round(image.shape[0] * width / image.shape[1]))
    return np.asarray(cv2.resize(image, size, interpolation=cv2.INTER_AREA), np.uint8)


def main() -> int:
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        cutsheet(["sheets", "--paper", "8.5x11", "--out", str(work)])
        pdf = work / "calibration-8.5x11.pdf"
        rasters = {"front": render_page(pdf, 0), "back": misprinted(render_page(pdf, 1))}
        for side, raster in rasters.items():
            faces = [card_face(c, raster, PAGE, side) for c in cuts()]
            cv2.imwrite(str(work / f"{side}.jpg"), photograph(faces, seed=7, angles=ANGLES))
        code = cutsheet(
            ["read", "--front", str(work / "front.jpg"), "--back", str(work / "back.jpg"), "--out", str(work)]
        )
        cv2.imwrite(str(docs / "sheet.png"), shrink(rasters["front"], 850))
        for name, source in (("photo.jpg", "front.jpg"), ("reading.jpg", "overlay-front.jpg")):
            cv2.imwrite(
                str(docs / name),
                shrink(np.asarray(cv2.imread(str(work / source)), np.uint8), 1200),
                [cv2.IMWRITE_JPEG_QUALITY, 84],
            )
    return code


if __name__ == "__main__":
    sys.exit(main())
