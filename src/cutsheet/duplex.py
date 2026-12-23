"""Pair front and back cards, read the duplex flip, and fit how the back is turned and shifted.

The fitted motion is the correction: the printed art behind a paper point is the front point flipped,
then turned about the sheet centre and shifted. Applying the same turn and shift to the back page
before printing puts it back. Positive turn is clockwise as the page is seen; y runs down.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from cutsheet.arrays import Array, Mask
from cutsheet.cards import Card, card_geometry
from cutsheet.sheet import Sheet

FLIPS = ("top-bottom", "left-right")

# Below this the two flip hypotheses cannot be told apart from card positions alone.
FLIP_DECISIVE_IN = 0.1
# A back card whose front was not read pairs with a neighbour a card pitch away; anything
# farther than this from its flipped front is such a mispairing, never a real duplex offset.
MAX_PAIR_MISS_IN = 0.5
# Nearer to square than this, measuring noise would decide which side is the long one.
SQUARE_RATIO = 0.98
# A normal read fits every corner within this; one farther off was read badly.
MAX_CORNER_MISS_IN = 0.008


@dataclass(frozen=True)
class Duplex:
    flip: str
    flip_decided_by: str
    positions_favour_other_flip: bool
    flip_median_miss_in: dict[str, float]
    shift_x: float
    shift_y: float
    turn_deg: float
    fit_residual_in: float  # the farthest a used back corner lies from the fitted motion
    cards_used: int
    cards_dropped: int
    corners_left_out: tuple[str, ...]  # one label per badly fitting corner: its card


def flip_points(points: Array, sheet: Sheet, flip: str) -> Array:
    if flip == "top-bottom":
        return np.asarray([0.0, sheet.height_in] + points * [1.0, -1.0], np.float64)
    return np.asarray([sheet.width_in, 0.0] + points * [-1.0, 1.0], np.float64)


def match_back(front: list[Card], back: list[Card], sheet: Sheet, flip: str) -> list[tuple[Card, float]]:
    """Each back card's nearest flipped front card, and how far apart their centres are."""
    centers = [flip_points(card_geometry(f.corners_in).center, sheet, flip) for f in front]
    pairs = []
    for b in back:
        center = card_geometry(b.corners_in).center
        distances = [float(np.linalg.norm(e - center)) for e in centers]
        nearest = int(np.argmin(distances))
        pairs.append((front[nearest], distances[nearest]))
    return pairs


def turn_in_place_flip(front: list[Card], back: list[Card]) -> str | None:
    """Read the flip from cards turned over where they lay, along their long side.

    A card turned about its long edge keeps its photo position. Its sheet frame then looks the same as
    on the front (0 degrees apart) when the sheet flips about the page's x axis for a landscape card, and
    turned 180 degrees when it flips about the other; the answer swaps for a portrait card.
    """
    turns: list[tuple[complex, bool]] = []
    for b in back:
        f = min(front, key=lambda f: float(np.linalg.norm(f.photo_center - b.photo_center)))
        g = card_geometry(f.corners_in)
        if np.linalg.norm(f.photo_center - b.photo_center) > 0.5 * min(g.width, g.height) * f.px_per_in:
            continue
        if min(g.width, g.height) > SQUARE_RATIO * max(g.width, g.height):
            continue  # a square card has no long side to turn along
        rel = math.radians(b.frame_angle_deg - f.frame_angle_deg)
        turns.append((complex(math.cos(rel), math.sin(rel)), g.width >= g.height))
    if not turns or len(turns) < min(3, len(back)):
        return None
    mean = sum(t for t, _ in turns) / len(turns)
    if abs(mean) < 0.8:
        return None
    unturned = mean.real > 0
    landscape = sum(1 for _, land in turns if land) * 2 >= len(turns)
    return "top-bottom" if unturned == landscape else "left-right"


def rigid_fit(source: Array, target: Array) -> tuple[Array, Array]:
    """The rotation and translation that best carry source points onto target points."""
    cs, ct = source.mean(0), target.mean(0)
    u, _, vt = np.linalg.svd((source - cs).T @ (target - ct))
    keep_handedness = np.diag([1.0, np.sign(np.linalg.det(u @ vt))])
    rotation = np.asarray((u @ keep_handedness @ vt).T, np.float64)
    return rotation, np.asarray(ct - rotation @ cs, np.float64)


def robust_fit(source: Array, target: Array) -> tuple[Array, Array, Mask]:
    """rigid_fit without badly read corners; the third value marks the points kept.

    A single piece has only its four corners, too few to tell which one is wrong, so all are kept.
    """
    keep = np.ones(len(source), bool)
    while True:
        rotation, translation = rigid_fit(source[keep], target[keep])
        residual = np.linalg.norm(source @ rotation.T + translation - target, axis=1)
        limit = max(3 * float(np.median(residual)), MAX_CORNER_MISS_IN)
        worst = int(np.argmax(np.where(keep, residual, 0.0)))
        if len(source) < 8 or residual[worst] <= limit or keep.sum() <= len(source) // 2:
            return rotation, translation, keep
        keep[worst] = False


def card_label(card: Card) -> str:
    return f"r{card.slot[1] + 1}c{card.slot[0] + 1}" if card.slot else "the sheet"


def fit_duplex(front: list[Card], back: list[Card], sheet: Sheet, forced_flip: str | None) -> Duplex | None:
    if not front or not back:
        return None
    miss = {f: float(np.median([d for _, d in match_back(front, back, sheet, f)])) for f in FLIPS}
    decisive = abs(miss["top-bottom"] - miss["left-right"]) >= FLIP_DECISIVE_IN
    best = min(miss, key=lambda f: miss[f])
    turned = turn_in_place_flip(front, back)
    if forced_flip:
        flip, decided_by = forced_flip, "option"
    elif turned:
        flip, decided_by = turned, "turn-in-place"
    elif decisive:
        flip, decided_by = best, "photos"
    else:
        # A mirror-symmetric grid lands on itself either way: the photos fit both.
        flip, decided_by = "top-bottom", "assumed"
    pairs = match_back(front, back, sheet, flip)
    source, target, labels = [], [], []
    for b, (f, distance) in zip(back, pairs, strict=True):
        if distance > MAX_PAIR_MISS_IN:
            continue
        for point in flip_points(f.corners_in, sheet, flip):
            source.append(point)
            target.append(b.corners_in[np.argmin(np.linalg.norm(b.corners_in - point, axis=1))])
            labels.append(card_label(f))
    if not source:
        return None
    flipped, found = np.array(source), np.array(target)
    rotation, translation, keep = robust_fit(flipped, found)
    center = np.array([sheet.width_in / 2, sheet.height_in / 2])
    shift = rotation @ center + translation - center
    residual = np.linalg.norm(flipped[keep] @ rotation.T + translation - found[keep], axis=1)
    used = len(source) // 4
    return Duplex(
        flip=flip,
        flip_decided_by=decided_by,
        positions_favour_other_flip=bool(turned and decisive and not forced_flip and best != flip),
        flip_median_miss_in={k: round(v, 4) for k, v in miss.items()},
        shift_x=float(shift[0]),
        shift_y=float(shift[1]),
        turn_deg=math.degrees(math.atan2(rotation[1, 0], rotation[0, 0])),
        fit_residual_in=float(residual.max()),
        cards_used=used,
        cards_dropped=len(back) - used,
        corners_left_out=tuple(label for label, kept in zip(labels, keep, strict=True) if not kept),
    )
