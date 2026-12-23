"""Stand-in for a phone photo of cut cards, made from the real generated PDF.

The sheet raster is the PDF page rendered by PDFium, so the codes are the ones a shop
would print. Cards are cut from it with a planted shift, turn and duplex offset, laid on a
dark surface, then warped, blurred, lit unevenly, noised and JPEG-compressed like a photo.
"""

from __future__ import annotations

import math

import cv2
import numpy as np
import pypdfium2 as pdfium

SHEET_DPI = 600


def render_page(pdf_path, page_no: int, dpi: int = SHEET_DPI) -> np.ndarray:
    document = pdfium.PdfDocument(str(pdf_path))
    try:
        # PDFium rounds the bitmap size up: 11 in at 600 dpi comes out as 6601 rows without the hair off
        # the scale, and the whole page lands a pixel low.
        gray = document[page_no].render(scale=dpi / 72 * (1 - 1e-9), grayscale=True).to_numpy()
        return np.array(gray).reshape(gray.shape[:2])
    finally:
        document.close()


class Cut:
    """One card cut from a sheet: top-left corner and edge directions in sheet inches."""

    def __init__(self, tl: object, w: float, h: float, turn_deg: float = 0.0) -> None:
        t = math.radians(turn_deg)
        self.tl = np.array(tl, float)
        self.w, self.h = w, h
        self.ex = np.array([math.cos(t), math.sin(t)])
        self.ey = np.array([-math.sin(t), math.cos(t)])

    def corners(self) -> np.ndarray:
        tr = self.tl + self.w * self.ex
        return np.array([self.tl, tr, tr + self.h * self.ey, self.tl + self.h * self.ey])


def card_face(
    cut: Cut, sheet_raster: np.ndarray, sheet_size, side: str, flip="top-bottom", offset=(0.0, 0.0)
):
    """Pixels of one card face, as seen looking at that face with the card upright."""
    dpi = SHEET_DPI
    W, H = sheet_size
    w, h = round(cut.w * dpi), round(cut.h * dpi)
    d = np.array(offset)
    # View coordinates (a, b) inches, a right and b down, to a point of the printed sheet.
    if side == "front":
        o, da, db = cut.tl, cut.ex, cut.ey
    elif flip == "top-bottom":
        o_f, da_f, db_f = cut.tl + cut.h * cut.ey, cut.ex, -cut.ey
        o, da, db = (
            np.array([o_f[0], H - o_f[1]]) + d,
            np.array([da_f[0], -da_f[1]]),
            np.array([db_f[0], -db_f[1]]),
        )
    else:
        o_f, da_f, db_f = cut.tl + cut.w * cut.ex, -cut.ex, cut.ey
        o, da, db = (
            np.array([W - o_f[0], o_f[1]]) + d,
            np.array([-da_f[0], da_f[1]]),
            np.array([-db_f[0], db_f[1]]),
        )
    M = np.array([[da[0], db[0], o[0]], [da[1], db[1], o[1]]]) * dpi
    M[:, :2] /= dpi
    return cv2.warpAffine(
        sheet_raster, M, (w, h), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_AREA, borderValue=255
    )


def photograph(
    faces, px_per_in=270, size=(4608, 3456), cols=3, tilt=0.05, seed=3, angles=None, scales=None
) -> np.ndarray:
    """Lay face images on a dark table and shoot them at an angle.

    angles gives each face's turn in degrees; by default each is upright or upside down, within 12 degrees.
    A list passed as scales receives each face's true photo pixels per inch, from the shot's own transform.
    """
    rng = np.random.default_rng(seed)
    W, H = size
    photo = np.full((H, W), 38, np.float32)
    photo += rng.normal(0, 6, photo.shape).astype(np.float32)
    photo = cv2.GaussianBlur(photo, (0, 0), 6)
    table_w, table_h = W / px_per_in, H / px_per_in
    rows = math.ceil(len(faces) / cols)
    cell_w, cell_h = table_w / cols, table_h / rows
    src = np.float32([[0, 0], [table_w, 0], [table_w, table_h], [0, table_h]])
    jitter = tilt * min(W, H)
    dst = np.clip(
        np.float32([[0, 0], [W, 0], [W, H], [0, H]]) + rng.uniform(-jitter, jitter, (4, 2)), 0, [W, H]
    ).astype(np.float32)
    T = cv2.getPerspectiveTransform(src, dst)
    for i, face in enumerate(faces):
        tex = face.astype(np.float32) * 0.92 + 12
        r, c = divmod(i, cols)
        cx, cy = (c + 0.5) * cell_w + rng.uniform(-0.15, 0.15), (r + 0.5) * cell_h + rng.uniform(-0.1, 0.1)
        drawn = rng.choice([0, 180]) + rng.uniform(-12, 12)
        ang = math.radians(drawn if angles is None else angles[i])
        R = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
        fh, fw = face.shape
        A = np.eye(3)
        A[:2, :2] = R / SHEET_DPI
        A[:2, 2] = np.array([cx, cy]) - R @ np.array([fw, fh]) / SHEET_DPI / 2
        M = T @ A
        if scales is not None:
            p0, p1, p2 = (
                M @ np.array([x, y, 1.0])
                for x, y in ((fw / 2, fh / 2), (fw / 2 + SHEET_DPI, fh / 2), (fw / 2, fh / 2 + SHEET_DPI))
            )
            p0, p1, p2 = p0[:2] / p0[2], p1[:2] / p1[2], p2[:2] / p2[2]
            scales.append(float((np.linalg.norm(p1 - p0) + np.linalg.norm(p2 - p0)) / 2))
        # Warping only the box the card lands in, not the whole frame, keeps the suite inside CI time.
        fh_px, fw_px = tex.shape
        ends = cv2.perspectiveTransform(np.float64([[[0, 0], [fw_px, 0], [fw_px, fh_px], [0, fh_px]]]), M)[0]
        x0, y0 = np.clip(np.floor(ends.min(0)).astype(int) - 2, 0, [W, H])
        x1, y1 = np.clip(np.ceil(ends.max(0)).astype(int) + 2, 0, [W, H])
        local = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], float) @ M
        warped = cv2.warpPerspective(tex, local, (x1 - x0, y1 - y0), flags=cv2.INTER_AREA)
        mask = cv2.warpPerspective(
            np.ones(tex.shape, np.float32), local, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR
        )
        photo[y0:y1, x0:x1] = photo[y0:y1, x0:x1] * (1 - mask) + warped * mask
    yy, xx = np.mgrid[0:H, 0:W]
    photo *= 1.0 - 0.18 * (((xx - W * 0.35) / W) ** 2 + ((yy - H * 0.4) / H) ** 2)
    photo = cv2.GaussianBlur(photo, (0, 0), 1.1)
    photo += rng.normal(0, 3.0, photo.shape)
    photo = np.clip(photo, 0, 255).astype(np.uint8)
    _, enc = cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)
