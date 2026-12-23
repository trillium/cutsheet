"""Calibration sheet geometry.

A sheet is covered edge to edge with ArUco codes. Every code's id encodes its
grid cell, so a photo of any scrap of sheet says where on the sheet it came from.
The front uses the 4x4_1000 family and the back the 5x5_1000 family, so a photo
also says which side it shows.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from cutsheet.arrays import Array
from cutsheet.layouts import LayoutError, paper_name

FAMILIES = {
    "front": ("4x4_1000", cv2.aruco.DICT_4X4_1000),
    "back": ("5x5_1000", cv2.aruco.DICT_5X5_1000),
}
CODE_FRACTION = 0.7  # code edge as a share of the pitch; the rest is the white gap the cut edges are found in
# Both families hold 1000 ids; 11x17 at 1/3 in would need 1683 codes.
MAX_CODES = 1000
PITCHES = (1 / 3, 0.5)


def pitch_for(width_in: float, height_in: float) -> float:
    """1/3 in, or 1/2 in once 1/3 in would need more codes than the families hold."""
    for pitch in PITCHES:
        if math.ceil(width_in / pitch - 1e-9) * math.ceil(height_in / pitch - 1e-9) < MAX_CODES:
            return pitch
    raise LayoutError(f"paper {paper_name((width_in, height_in))} needs more than {MAX_CODES} codes")


@dataclass(frozen=True)
class Sheet:
    width_in: float
    height_in: float
    pitch_in: float

    @classmethod
    def for_size(cls, width_in: float, height_in: float) -> Sheet:
        return cls(width_in, height_in, pitch_for(width_in, height_in))

    @property
    def paper(self) -> str:
        return paper_name((self.width_in, self.height_in))

    @property
    def cols(self) -> int:
        return math.ceil(self.width_in / self.pitch_in - 1e-9)

    @property
    def rows(self) -> int:
        return math.ceil(self.height_in / self.pitch_in - 1e-9)

    @property
    def code_count(self) -> int:
        return self.cols * self.rows

    @property
    def code_in(self) -> float:
        return self.pitch_in * CODE_FRACTION

    def code_corners_in(self, code_id: int) -> Array:
        """Outer corners of a code in sheet inches, clockwise from top-left."""
        row, col = divmod(code_id, self.cols)
        cx, cy = (col + 0.5) * self.pitch_in, (row + 0.5) * self.pitch_in
        h = self.code_in / 2
        return np.array([[cx - h, cy - h], [cx + h, cy - h], [cx + h, cy + h], [cx - h, cy + h]])


def dictionary(side: str) -> cv2.aruco.Dictionary:
    return cv2.aruco.getPredefinedDictionary(FAMILIES[side][1])
