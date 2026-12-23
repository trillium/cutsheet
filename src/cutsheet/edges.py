"""Find where the paper ends, walking outward along the white gaps between code rows and columns."""

from __future__ import annotations

import math
from collections.abc import Callable

import cv2
import numpy as np

from cutsheet.arrays import Array, FloatGray, Gray
from cutsheet.sheet import Sheet

Line = tuple[Array, Array]  # a point on the line and its direction
Projection = Callable[[Array], Array]  # sheet inches to photo pixels


def sample(gray: FloatGray, pts: Array) -> Array:
    values = cv2.remap(
        gray,
        pts[:, 0].astype(np.float32).reshape(-1, 1),
        pts[:, 1].astype(np.float32).reshape(-1, 1),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    return np.asarray(values, np.float64).ravel()


def gap_lines(sheet: Sheet, lo: float, hi: float) -> list[float]:
    """Sheet coordinates of lines that run through the white gaps between code rows or columns."""
    first = math.ceil(lo / sheet.pitch_in)
    last = math.floor(hi / sheet.pitch_in)
    gap = sheet.pitch_in - sheet.code_in
    offsets = np.linspace(-0.3 * gap, 0.3 * gap, 5)
    return [float(k * sheet.pitch_in + o) for k in range(first, last + 1) for o in offsets]


def find_edge(
    gray: FloatGray, project: Projection, axis: str, fixed: float, start: float, outward: int
) -> float | None:
    """Walk outward from inside the card along one gap line to where the paper ends."""
    reach_in, step_in = 0.6, 0.002
    ts = np.arange(0, reach_in, step_in)
    along = start + outward * ts
    across = np.full_like(along, fixed)
    pts = np.stack([along, across] if axis == "x" else [across, along], 1)
    values = sample(gray, project(pts))
    paper = np.median(values[: max(5, len(values) // 6)])
    background = np.percentile(values, 5)
    if paper - background < 40:
        return None
    level = (paper + background) / 2
    below = np.nonzero(values < level)[0]
    if len(below) == 0 or below[0] == 0:
        return None
    i = below[0]
    v0, v1 = values[i - 1], values[i]
    frac = (v0 - level) / (v0 - v1)
    return float(along[i - 1] + outward * frac * step_in)


def fit_line(points: list[tuple[float, float]]) -> Line:
    """Least-squares line, refit after dropping points far from it."""
    pts = np.asarray(points, np.float64)

    def fit(p: Array) -> tuple[Array, Array]:
        mean = p.mean(0)
        _, _, vt = np.linalg.svd(p - mean)
        return mean, vt

    for _ in range(3):
        mean, vt = fit(pts)
        keep = np.abs((pts - mean) @ vt[1]) < max(3 * np.std((pts - mean) @ vt[1]), 0.002)
        if keep.all():
            break
        pts = pts[keep]
    mean, vt = fit(pts)
    return mean, vt[0]


def intersect(one: Line, other: Line) -> Array:
    (p1, d1), (p2, d2) = one, other
    t = np.linalg.solve(np.array([d1, -d2]).T, p2 - p1)
    return np.asarray(p1 + t[0] * d1, np.float64)


def cut_corners(gray: Gray, project: Projection, rough: Array, sheet: Sheet) -> Array | None:
    """The four cut corners in sheet inches, given a rough cloud of the card's points in sheet inches."""
    left, right = np.percentile(rough[:, 0], [0.5, 99.5])
    top, bottom = np.percentile(rough[:, 1], [0.5, 99.5])
    margin = 0.15
    # Once for the card, not once per line walked: a phone photo is 12 million pixels.
    floats = gray.astype(np.float32)
    edges: dict[str, Line] = {}
    for name, axis, outward, guess, lo, hi in (
        ("left", "x", -1, left, top + margin, bottom - margin),
        ("right", "x", 1, right, top + margin, bottom - margin),
        ("top", "y", -1, top, left + margin, right - margin),
        ("bottom", "y", 1, bottom, left + margin, right - margin),
    ):
        start = guess - outward * 0.25
        pts = []
        for fixed in gap_lines(sheet, lo, hi):
            hit = find_edge(floats, project, axis, fixed, start, outward)
            if hit is not None:
                pts.append((hit, fixed) if axis == "x" else (fixed, hit))
        if len(pts) < 4:
            return None
        edges[name] = fit_line(pts)
    return np.array(
        [
            intersect(edges["left"], edges["top"]),
            intersect(edges["right"], edges["top"]),
            intersect(edges["right"], edges["bottom"]),
            intersect(edges["left"], edges["bottom"]),
        ]
    )
