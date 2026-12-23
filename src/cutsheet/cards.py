"""Find each cut card in a photo, fit its photo-to-sheet map and find its four cut edges."""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from cutsheet.arrays import Array, Gray
from cutsheet.edges import cut_corners
from cutsheet.sheet import Sheet, dictionary

# The codes of a real card agree on where it lies: 0.88 or more of their corners fitted one map in the
# simulated photos. A few of the other side's codes can pass for this side's, but 0.25 or fewer fitted.
MIN_FITTING_SHARE = 0.5


@dataclass
class Card:
    side: str
    codes: int
    corners_in: Array  # sheet inches: top-left, top-right, bottom-right, bottom-left
    homography: Array  # sheet inches to photo pixels
    px_per_in: float
    photo_center: Array
    frame_angle_deg: float
    slot: tuple[int, int] | None = None  # (column, row) in the layout, from 0


@dataclass(frozen=True)
class Geometry:
    center: Array
    width: float
    height: float
    angle_deg: float


def card_geometry(corners: Array) -> Geometry:
    tl, tr, br, bl = corners
    return Geometry(
        center=corners.mean(0),
        width=float((np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2),
        height=float((np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2),
        angle_deg=float(math.degrees(math.atan2(tr[1] - tl[1], tr[0] - tl[0]))),
    )


def detect(gray: Gray, side: str) -> list[tuple[Array, int]]:
    """Every code of one side found in the image: its four corners in pixels and its id."""
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(dictionary(side), params)
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None:
        return []
    return [
        (np.asarray(c, np.float64).reshape(4, 2), int(i)) for c, i in zip(corners, ids.flatten(), strict=True)
    ]


def card_blobs(gray: Gray, min_area_frac: float = 0.01) -> list[Array]:
    """Pixel clouds of each bright card on the dark surface."""
    scale = 1000 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    _, mask = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = max(3, round(small.shape[1] * 0.012) | 1)
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(closed)
    blobs = []
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] > min_area_frac * closed.size:
            ys, xs = np.nonzero(labels == i)
            blobs.append(np.stack([xs, ys], 1).astype(np.float64) / scale)
    return blobs


def to_photo(homography: Array, pts_in: Array) -> Array:
    moved = cv2.perspectiveTransform(pts_in.reshape(-1, 1, 2).astype(np.float64), homography)
    return np.asarray(moved, np.float64).reshape(-1, 2)


def read_card(gray: Gray, blob: Array, sheet: Sheet, side: str) -> Card | None:
    xs, ys = blob[:, 0], blob[:, 1]
    pad = 10
    x0, y0 = max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad)
    crop = gray[y0 : int(ys.max()) + 1 + pad, x0 : int(xs.max()) + 1 + pad]
    valid = [(c, i) for c, i in detect(crop, side) if i < sheet.code_count]
    if len(valid) < 6:
        return None
    src = np.concatenate([sheet.code_corners_in(i) for _, i in valid])
    dst = np.concatenate([c for c, _ in valid]) + np.array([x0, y0], np.float64)
    found, fitting = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)
    if found is None or np.mean(fitting) < MIN_FITTING_SHARE:
        return None
    homography = np.asarray(found, np.float64)
    rough = to_photo(np.linalg.inv(homography), blob[:: max(1, len(blob) // 4000)])
    corners = cut_corners(gray, lambda pts: to_photo(homography, pts), rough, sheet)
    if corners is None:
        return None
    quad = to_photo(homography, corners)
    size = card_geometry(corners)
    photo_w = (np.linalg.norm(quad[1] - quad[0]) + np.linalg.norm(quad[2] - quad[3])) / 2
    photo_h = (np.linalg.norm(quad[3] - quad[0]) + np.linalg.norm(quad[2] - quad[1])) / 2
    center = corners.mean(0)
    origin, along_x = to_photo(homography, np.array([center, center + np.array([1.0, 0.0])]))
    return Card(
        side=side,
        codes=len(valid),
        corners_in=corners,
        homography=homography,
        px_per_in=float((photo_w / size.width + photo_h / size.height) / 2),
        photo_center=origin,
        frame_angle_deg=float(math.degrees(math.atan2(*(along_x - origin)[::-1]))),
    )


def read_photo(gray: Gray, sheet: Sheet, side: str) -> list[Card]:
    cards = (read_card(gray, blob, sheet, side) for blob in card_blobs(gray))
    return [card for card in cards if card is not None]
