"""Read the text of a PDF page back, with each run's size, shade and box."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c


@dataclass(frozen=True)
class TextRun:
    text: str
    size: float
    gray: int
    left: float
    top: float  # from the top of the page, in points
    right: float
    bottom: float


def text_runs(path, page_no: int = 0) -> list[TextRun]:
    page = pdfium.PdfDocument(str(path))[page_no]
    height = page.get_size()[1]
    text_page = page.get_textpage()
    runs = []
    for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_TEXT]):
        length = pdfium_c.FPDFTextObj_GetText(obj.raw, text_page.raw, None, 0)
        buffer = ctypes.create_string_buffer(length)
        pdfium_c.FPDFTextObj_GetText(
            obj.raw, text_page.raw, ctypes.cast(buffer, ctypes.POINTER(pdfium_c.FPDF_WCHAR)), length
        )
        size = ctypes.c_float()
        pdfium_c.FPDFTextObj_GetFontSize(obj.raw, ctypes.byref(size))
        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        pdfium_c.FPDFPageObj_GetFillColor(obj.raw, r, g, b, a)
        left, bottom, right, top = obj.get_bounds()
        # PDFium adds a space to a run that another run follows on the same line.
        text = buffer.raw.decode("utf-16-le").rstrip("\x00").strip()
        runs.append(TextRun(text, size.value, r.value, left, height - top, right, height - bottom))
    return runs
