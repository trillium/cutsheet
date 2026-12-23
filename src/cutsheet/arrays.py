"""The array types the modules share."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]  # points and matrices
Gray = NDArray[np.uint8]  # a one-channel image
Mask = NDArray[np.bool_]  # which entries of an array are kept
