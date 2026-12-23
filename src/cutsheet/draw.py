"""Draw the two-page (front, back) calibration PDF."""

from __future__ import annotations

from pathlib import Path

import cv2
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from cutsheet.sheet import FAMILIES, Sheet, dictionary

LABEL_PT = 4.2
FONT = "Helvetica"
GRAY = 0.62
PALE = 0.85
NUMBER_SPACING_IN = 1.5  # a card 2 in or more each way carries a whole number


def code_rects(sheet: Sheet, side: str, code_id: int) -> list[tuple[float, float, float, float]]:
    """Black runs of one code as (left, top, right, bottom) points from the top-left of the page.

    Vertical neighbours with equal spans are merged.
    """
    d = dictionary(side)
    n = d.markerSize + 2
    black = cv2.aruco.generateImageMarker(d, code_id, n) < 128
    x0, y0 = sheet.code_corners_in(code_id)[0]
    cell = sheet.code_in / n
    runs: dict[tuple[int, int], list[int]] = {}
    for r in range(n):
        c = 0
        while c < n:
            if not black[r, c]:
                c += 1
                continue
            start = c
            while c < n and black[r, c]:
                c += 1
            runs.setdefault((start, c), []).append(r)
    rects = []
    for (c0, c1), rows in runs.items():
        first = rows[0]
        for row, following in zip(rows, [*rows[1:], None], strict=True):
            if following == row + 1:
                continue
            rects.append(
                (
                    float(x0 + c0 * cell) * 72,
                    float(y0 + first * cell) * 72,
                    float(x0 + c1 * cell) * 72,
                    float(y0 + (row + 1) * cell) * 72,
                )
            )
            if following is not None:
                first = following
    return rects


def stamp_text(sheet: Sheet, side: str) -> str:
    pitch = "1/3" if abs(sheet.pitch_in - 1 / 3) < 1e-9 else f"{sheet.pitch_in:g}"
    return f"{side.upper()} {sheet.paper} in  pitch {pitch} in  {FAMILIES[side][0]}"


class Page:
    """One PDF page addressed from its top-left corner, in points."""

    def __init__(self, canvas: Canvas, height_pt: float) -> None:
        self.canvas, self.height = canvas, height_pt

    def text(self, x: float, y: float, text: str, size: float, gray: float) -> None:
        self.canvas.setFillGray(gray)
        self.canvas.setFont(FONT, size)
        self.canvas.drawString(x, self.height - y, text)

    def black(self, rects: list[tuple[float, float, float, float]]) -> None:
        path = self.canvas.beginPath()
        for left, top, right, bottom in rects:
            # Exact edges: the reader takes code corners as drawn, so a rectangle grown to hide seams
            # would shift every reading. Runs that touch inside one path fill without a seam.
            path.rect(left, self.height - bottom, right - left, bottom - top)
        self.canvas.setFillGray(0)
        self.canvas.drawPath(path, stroke=0, fill=1)


def draw_sheet_number(page: Page, sheet: Sheet, number: int) -> None:
    """Repeat a pale number in the white gaps so every cut card shows which sheet it came from."""
    text = f"No. {number}"
    width_pt = stringWidth(text, FONT, 4)
    for j in range(1, sheet.rows):
        y_in = j * sheet.pitch_in
        # Whole-inch gap rows hold the gray labels, and row 1 holds the stamp.
        if abs(y_in - round(y_in)) < 0.1:
            continue
        x_in = 0.4 + (j % 2) * NUMBER_SPACING_IN / 2
        while x_in * 72 + width_pt < sheet.width_in * 72 - 0.2 * 72:
            if not (j == 1 and x_in < 4.2):
                page.text(x_in * 72, y_in * 72 + 1.6, text, 4, PALE)
            x_in += NUMBER_SPACING_IN


def draw_page(page: Page, sheet: Sheet, side: str, sheet_number: int | None) -> None:
    # Text goes first so a code always wins where a label overlaps it.
    # A whole-inch line on the page edge would print half off the paper, so it gets no label.
    for ix in range(1, int(sheet.width_in - 1e-9) + 1):
        for iy in range(1, int(sheet.height_in - 1e-9) + 1):
            text = f"{ix},{iy}"
            width = stringWidth(text, FONT, LABEL_PT)
            page.text(ix * 72 - width / 2, iy * 72 + LABEL_PT * 0.35, text, LABEL_PT, GRAY)
    # The stamp sits in the white gap between the first and second code rows.
    page.text(0.5 * 72, sheet.pitch_in * 72 + 1.4, stamp_text(sheet, side), 3.5, GRAY)
    if sheet_number is not None:
        draw_sheet_number(page, sheet, sheet_number)
    for code_id in range(sheet.code_count):
        page.black(code_rects(sheet, side, code_id))


def build_pdf(sheet: Sheet, path: Path, sheet_number: int | None = None) -> None:
    size = (sheet.width_in * 72, sheet.height_in * 72)
    canvas = Canvas(str(path), pagesize=size, pageCompression=1)
    for side in ("front", "back"):
        draw_page(Page(canvas, size[1]), sheet, side, sheet_number)
        canvas.showPage()
    canvas.save()
